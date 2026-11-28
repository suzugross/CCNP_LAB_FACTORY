# M15 — Building a tunnel: RSVP and steering traffic

This page turns a computed path into one that carries traffic. It covers what a TE tunnel is, how RSVP signals it hop by
hop and hands out the labels, and the three ways to put traffic into it.

It is part of 3.2 of the blueprint, and Task M15-2 of lab XRT-18 uses it. The IGP extensions and CSPF are on
[The TE foundation](g0-m15-igp-cspf.html); explicit paths, bandwidth, affinity, priorities and reoptimization are on
[Choosing the path](g4-m15-constraints.html); protection is on [Fast Reroute](g6-m15-frr.html).

## 1. What it is good for

### 1.1 The problem: a path is computed, and nothing is on it

The core of XRT-18 is six routers running IS-IS, with the metrics shown on the links. PE1 and PE2 are joined by an upper
path through P1 and P2 (total metric 30) and a lower path through P3 and P4 (total 60), with P1–P3 and P2–P4 linking
the two. CE1 and CE2 are the customers.

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.8, 1], label: "PE1"}
  P1: {at: [3.7, 0], label: "P1"}
  P2: {at: [5.7, 0], label: "P2"}
  P3: {at: [3.7, 2], label: "P3"}
  P4: {at: [5.7, 2], label: "P4"}
  PE2: {at: [7.6, 1], label: "PE2"}
  CE2: {at: [9.4, 1], kind: host, label: "CE2"}
links:
  - {a: CE1, b: PE1, label: "172.16.1.0/24"}
  - {a: PE1, b: P1, label: "10"}
  - {a: P1, b: P2, label: "10"}
  - {a: P2, b: PE2, label: "10"}
  - {a: PE1, b: P3, label: "20"}
  - {a: P3, b: P4, label: "20"}
  - {a: P4, b: PE2, label: "20"}
  - {a: P1, b: P3, label: "10"}
  - {a: P2, b: P4, label: "10"}
  - {a: PE2, b: CE2, label: "172.16.2.0/24"}
:::

After [The TE foundation](g0-m15-igp-cspf.html), every core router knows the TE topology and PE1 can compute a path
under constraints. The packets have not been told. CE1's traffic still goes hop by hop along the IGP's shortest path, as
plain IP.

```console
CE1#traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 2
Type escape sequence to abort.
Tracing the route to 172.16.2.1
VRF info: (vrf in name/id, vrf out name/id)
  1 172.16.1.254 2 msec
  2 10.0.13.3 1 msec
  3 10.0.34.4 2 msec
  4 10.0.24.2 2 msec
  5 172.16.2.1 3 msec
```

IP forwarding has two limits here. Each router decides for itself, so PE1 cannot tell P1 which way to send a packet. And
each decides by destination alone, so everything going to one place takes the same path, whatever it needs.

### 1.2 What came before: bending the metrics

Raising a link's metric does move traffic off it, but it moves all of it, at every router whose shortest path used that
link. You cannot move only CE1's traffic this way, and nothing is reserved on the path it lands on.

Static routes can place one destination, but you write one on every router along the path and rewrite them all when the
path changes. That is one route with as many authors as it has hops.

### 1.3 The answer: the ingress picks the path, and labels hold it there

- **The ingress decides**: PE1 computes the whole path, or is given one. The routers on the path follow it; they do not
  compute it.
- **RSVP lays it down**: messages travel along the path, reserve bandwidth, and hand out a label at each hop.
- **Labels carry the packets**: once PE1 pushes the first label, P1 and P2 forward by label and do not use the
  destination address.
- **You choose what goes in**: a tunnel carries nothing until something is routed into it (section 2.6).

## 2. How it works

This page follows one tunnel, tunnel-te1 from PE1 to PE2, on the upper path, asking for 10 Mbps. Sections 2.1 to 2.5
bring it up. Sections 2.6 to 2.9 put traffic into it.

### 2.1 A TE tunnel is a one-way LSP

A TE tunnel is an LSP (label switched path) that the ingress router sets up on purpose. Along it, routers take one of
three roles.

- **Headend**: where the tunnel starts (PE1). It is the only router with the tunnel in its configuration. It computes
  the path and starts the signalling.
- **Midpoint**: the routers in between (P1 and P2). They have no tunnel configuration and learn about the tunnel from
  RSVP.
- **Tail**: where the tunnel ends (PE2). It has no tunnel configuration either.

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.8, 1], label: "PE1 (headend)"}
  P1: {at: [3.7, 0], label: "P1 (midpoint)"}
  P2: {at: [5.7, 0], label: "P2 (midpoint)"}
  P3: {at: [3.7, 2], label: "P3"}
  P4: {at: [5.7, 2], label: "P4"}
  PE2: {at: [7.6, 1], label: "PE2 (tail)"}
  CE2: {at: [9.4, 1], kind: host, label: "CE2"}
links:
  - {a: CE1, b: PE1, style: dashed}
  - {a: PE1, b: P1, label: "tunnel-te1 →"}
  - {a: P1, b: P2, label: "tunnel-te1 →"}
  - {a: P2, b: PE2, label: "tunnel-te1 →"}
  - {a: PE1, b: P3, style: dashed}
  - {a: P3, b: P4, style: dashed}
  - {a: P4, b: PE2, style: dashed}
  - {a: P1, b: P3, style: dashed}
  - {a: P2, b: P4, style: dashed}
  - {a: PE2, b: CE2, style: dashed}
:::

Each router's display counts the tunnel under its own role. P1 counts a midpoint, and PE2 a tail.

```console
RP/0/RP0/CPU0:P1#show mpls traffic-eng tunnels brief

                     TUNNEL NAME         DESTINATION      STATUS  STATE
                          PE1_t1          10.255.0.2          up  up
Displayed 0 (of 0) heads, 1 (of 1) midpoints, 0 (of 0) tails
Displayed 0 up, 0 down, 0 recovering, 0 recovered heads
RP/0/RP0/CPU0:PE2#show mpls traffic-eng tunnels brief

                     TUNNEL NAME         DESTINATION      STATUS  STATE
                          PE1_t1          10.255.0.2          up  up
Displayed 0 (of 0) heads, 0 (of 0) midpoints, 1 (of 1) tails
Displayed 0 up, 0 down, 0 recovering, 0 recovered heads
```

The tunnel runs in one direction only. With tunnel-te1 up from PE1 to PE2, PE2 still reaches CE1's network by the IGP,
through its physical interface. A tunnel from PE1 to PE2 makes no promises about PE2 to PE1.

```console
RP/0/RP0/CPU0:PE2#show route 172.16.1.0/24

Routing entry for 172.16.1.0/24
  Known via "isis CORE", distance 115, metric 30, type level-2
  Installed Nov 23 09:27:19.543 for 00:05:00
  Routing Descriptor Blocks
    10.0.24.4, from 10.255.0.1, via GigabitEthernet0/0/0/0
      Route metric is 30
  No advertising protos. 
```

### 2.2 Path goes downstream: announcing the tunnel

Once PE1 has its path, it sends an RSVP **Path** message towards PE2, one hop at a time along that path. Path tells each
router downstream what is being set up. It carries these objects.

| Object | What it carries | In this tunnel |
|---|---|---|
| SESSION | The tunnel's identity: destination, tunnel ID, extended tunnel ID | 10.255.0.2, 1, 10.255.0.1 |
| SENDER_TEMPLATE | The headend's address and the LSP ID | 10.255.0.1, LSP 2 |
| SENDER_TSPEC | The bandwidth requested | 10 Mbps |
| LABEL_REQUEST | A request for a label for this tunnel | Present |
| ERO | The path, as a list of hops | 10.0.13.3, 10.0.34.4, 10.0.24.2, 10.255.0.2 |
| SESSION_ATTRIBUTE | Setup and hold priorities, protection flags, the tunnel's name | 7 and 7, none, PE1_t1 |

The **ERO** (Explicit Route Object) is the path written out. `Strict` means the next hop must be directly connected.
Each router removes the entries it has passed before sending Path on. PE1 sends four entries; the ERO that reaches PE2
holds two, and both are PE2's own addresses. By the end, the directions say only "you are here".

```console
RP/0/RP0/CPU0:PE1#show rsvp session detail
SESSION: IPv4-LSP Addr: 10.255.0.2, TunID: 1, ExtID: 10.255.0.1
...
 LSPId: 2
 Tunnel Name: PE1_t1
  RSVP Path Info:
...
   Explicit Route:
     Strict, 10.0.13.3/32
     Strict, 10.0.34.4/32
     Strict, 10.0.24.2/32
     Strict, 10.255.0.2/32
...
RP/0/RP0/CPU0:PE2#show mpls traffic-eng tunnels 1 detail
...
LSP Tunnel 10.255.0.1 1 [2] is signalled, Signaling State: up
  Tunnel Name: PE1_t1 Tunnel Role: Tail
...
      Incoming:
        Explicit Route:
          Strict, 10.0.24.2
          Strict, 10.255.0.2
```

### 2.3 Resv goes upstream: the downstream router assigns the label

When Path reaches PE2, PE2 answers with a **Resv** message, which travels back along the same hops. In RSVP, Resv
is what makes the reservation at each hop; IOS XR may hold the bandwidth briefly once Path has passed (the `BW HELD` column,
with a 15-second hold time). It also carries a **LABEL** object: the label the sender of
this Resv wants to receive for this tunnel. So a label always travels upstream, and it is chosen by the router that will
receive it.

Going back from PE2:

- **PE2** asks P2 for no label at all, with the value `implicit-null` (section 2.4).
- **P2** assigns 24000, installs "in 24000, out Pop", and sends Resv with 24000 to P1.
- **P1** assigns its own 24000, installs "in 24000, out 24000", and sends Resv with 24000 to PE1.
- **PE1** receives 24000. That is the label it will push.

```console
RP/0/RP0/CPU0:PE1#show mpls forwarding
Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes       
Label  Label       or ID              Interface                    Switched    
------ ----------- ------------------ ------------ --------------- ------------
24000  24000       TE: 1              Gi0/0/0/0    10.0.13.3       0           
RP/0/RP0/CPU0:P1#show mpls forwarding
...
24000  24000       TE: 1              Gi0/0/0/1    10.0.34.4       0           
RP/0/RP0/CPU0:P2#show mpls forwarding
...
24000  Pop         TE: 1              Gi0/0/0/1    10.0.24.2       0           
```

Every number above is 24000, and they are not one label. P2 chose its 24000 and P1 chose its own, and each means
something only on arrival at the router that chose it. On PE1's line, read the `Outgoing Label` column: that 24000 is
what PE1 pushes. The labels share a number and nothing else.

### 2.4 PHP: taking the label off one hop early

PE2 is the end of the tunnel, so a label arriving there would only be removed before PE2 looked up the IP address: two
lookups for one packet. With **PHP** (penultimate hop popping), PE2 signals `implicit-null`, and P2, the hop before it,
removes the label. PE2 receives plain IP and does one lookup.

```console
RP/0/RP0/CPU0:PE2#show mpls traffic-eng tunnels 1 detail
...
LSP Tunnel 10.255.0.1 1 [2] is signalled, Signaling State: up
  Tunnel Name: PE1_t1 Tunnel Role: Tail
  InLabel: GigabitEthernet0/0/0/0, implicit-null
```

P2's `Pop` in section 2.3 is the other half of this. PE2's request for a label is a request for no label.

### 2.5 Soft state: what is not refreshed disappears

RSVP keeps its state as **soft state**. The Path and Resv state each router holds is not permanent: neighbors send Path
and Resv again at intervals, and state that stops being refreshed times out. Given enough silence, a tunnel goes away.

By the documents, IOS XR refreshes every 45 seconds by default and allows 4 missed refreshes; RFC 2205 suggests 30
seconds. The [Appendix](g8-m15-appendix.html) has more on refresh.

Besides the two setup messages, RSVP has four more, which remove state or report errors without waiting for a timeout.

| Message | Direction | What it does |
|---|---|---|
| Path | Downstream | Sets up and refreshes the path state |
| Resv | Upstream | Reserves, carries the label, refreshes the reservation |
| PathTear | Downstream | Removes the path state |
| ResvTear | Upstream | Removes the reservation |
| PathErr | Upstream | Reports a path error towards the headend |
| ResvErr | Downstream | Reports a reservation error towards the tail |

### 2.6 A tunnel that is up carries nothing

Now the tunnel is up, and CE1's traffic has not moved. `AutoRoute` is `disabled`, and the route to CE2's network is still
the IS-IS route through the physical interface, with P1 as the next hop. The road is open and there are no cars on it.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected
...
    AutoRoute: disabled  LockDown: disabled   Policy class: not set
...
RP/0/RP0/CPU0:PE1#show route 172.16.2.0/24

Routing entry for 172.16.2.0/24
  Known via "isis CORE", distance 115, metric 30, type level-2
  Installed Nov 23 09:27:26.520 for 00:03:33
  Routing Descriptor Blocks
    10.0.13.3, from 10.255.0.2, via GigabitEthernet0/0/0/0
      Route metric is 30
  No advertising protos. 
```

There are three ways to put traffic in. They differ in what enters the tunnel and in who else finds out.

### 2.7 autoroute announce: a shortcut only the headend knows

`autoroute announce` makes the headend's IGP use the tunnel as the next hop for the tail and for whatever is reached
through the tail. The route stays an IS-IS route with the same metric (30); what changes is the next hop. P2's loopback
is on the path but not behind the tail, so it stays on the physical interface.

```console
RP/0/RP0/CPU0:PE1#show route 172.16.2.0/24

Routing entry for 172.16.2.0/24
  Known via "isis CORE", distance 115, metric 30, type level-2
  Installed Nov 23 09:31:46.915 for 00:00:19
  Routing Descriptor Blocks
    10.255.0.2, from 10.255.0.2, via tunnel-te1
      Route metric is 30
  No advertising protos. 
RP/0/RP0/CPU0:PE1#show route 10.255.0.4/32

Routing entry for 10.255.0.4/32
  Known via "isis CORE", distance 115, metric 20, type level-2
  Installed Nov 23 09:27:26.520 for 00:04:40
  Routing Descriptor Blocks
    10.0.13.3, from 10.255.0.4, via GigabitEthernet0/0/0/0
      Route metric is 20
  No advertising protos. 
```

None of this is advertised. PE1's LSP, read from P3, has the same sequence number and checksum before and after the
change (the first output below is before, the second after), and P3's route to CE2's network still goes through P1.
PE1 has found a shortcut and told no one.

```console
P3#show isis database verbose PE1.00-00
...
LSPID                 LSP Seq Num  LSP Checksum  LSP Holdtime/Rcvd      ATT/P/OL
PE1.00-00             0x00000008   0x5A1F                1196/1200      0/0/0
...
P3#show isis database verbose PE1.00-00
...
LSPID                 LSP Seq Num  LSP Checksum  LSP Holdtime/Rcvd      ATT/P/OL
PE1.00-00             0x00000008   0x5A1F                1170/1200      0/0/0
...
  Metric: 10         IS-Extended P1.00
...
  Metric: 20         IS-Extended P3.00
...
P3#show ip route 172.16.2.0
Routing entry for 172.16.2.0/24
  Known via "isis", distance 115, metric 30, type level-2
  Redistributing via isis CORE
  Last update from 10.0.35.3 on Ethernet0/1, 00:12:42 ago
  Routing Descriptor Blocks:
  * 10.0.35.3, from 10.255.0.2, 00:12:42 ago, via Ethernet0/1
      Route metric is 30, traffic share count is 1
```

### 2.8 Static routes: one destination at a time

A static route can name the tunnel as its outgoing interface. Only that destination enters the tunnel, and the rest of
the routing table is untouched. The route reads `Known via "static", distance 1, metric 0 (connected)` and
`directly connected, via tunnel-te1`.

Like autoroute, it is local to the headend. The static route is not advertised into the IGP, so the other routers hear
nothing and change nothing.

### 2.9 Forwarding adjacency: making the tunnel an IGP link

`forwarding-adjacency` (FA) advertises the tunnel in the IGP as a link between the headend and the tail. Unlike
autoroute, the other routers see it and can run their SPF over it.

It takes both ends. With only PE1 configured, PE1's LSP lists PE2 as a neighbor, PE2's does not list PE1, and P1's route
to PE2 does not change. SPF uses a link only when both ends advertise it, so a link announced from one side is a rumor.

```console
P3#show isis database verbose PE1.00-00
...
  Metric: 10         IS-Extended PE2.00
  Metric: 10         IS-Extended P1.00
...
  Metric: 20         IS-Extended P3.00
...
P3#show isis database verbose PE2.00-00
...
  Metric: 10         IS-Extended P2.00
...
  Metric: 20         IS-Extended P4.00
...
RP/0/RP0/CPU0:P1#show route 10.255.0.2/32
...
  Known via "isis CORE", distance 115, metric 20, type level-2
...
    10.0.34.4, from 10.255.0.2, via GigabitEthernet0/0/0/1
```

With both ends configured, each LSP lists the other, at metric 10 and without the TE sub-TLVs that the physical links
carry. P1 now has two equal-cost paths to PE2: through P2 (10 + 10), and through PE1 and the tunnel (10 + 10).

```console
P3#show isis database verbose PE1.00-00
...
  Metric: 10         IS-Extended PE2.00
  Metric: 10         IS-Extended P1.00
    Local Interface ID: 6, Remote Interface ID: 3
    Interface IP Address: 10.0.13.1
    Neighbor IP Address: 10.0.13.3
...
P3#show isis database verbose PE2.00-00
...
  Metric: 10         IS-Extended PE1.00
  Metric: 10         IS-Extended P2.00
    Local Interface ID: 3, Remote Interface ID: 4
    Interface IP Address: 10.0.24.2
    Neighbor IP Address: 10.0.24.4
...
RP/0/RP0/CPU0:P1#show route 10.255.0.2/32
...
  Known via "isis CORE", distance 115, metric 20, type level-2
...
    10.0.13.1, from 10.255.0.2, via GigabitEthernet0/0/0/0
...
    10.0.34.4, from 10.255.0.2, via GigabitEthernet0/0/0/1
```

The adjacency's metric is 10, while the upper path it rides has a metric of 30. That is how P1 comes to count PE1 and the
tunnel as a way to PE2 at all. If the tunnel's own path goes through P1, what P1 hands to PE1 comes straight back to P1
with a label on it: a thorough way to visit P1 twice.

The three ways compared:

| | `autoroute announce` | Static route | Forwarding adjacency |
|---|---|---|---|
| What enters the tunnel | The tail and what is reached through it | Only the destination written | Whatever SPF sends over the link |
| Who uses it | The headend | The headend | Any router in the IGP |
| In the LSP | No | No | Yes, as an adjacency |
| Configured on | The headend | The headend | Both ends, one tunnel each way |

## 3. Configuring it in IOS XR

### 3.1 The tunnel and autoroute

The tunnel rests on the TE and RSVP configuration of every core interface, from [The TE foundation](g0-m15-igp-cspf.html).
On top of that there are four blocks, and they act in this order: ① PE1 computes the path; ② it asks for the bandwidth,
and RSVP brings the tunnel up; ③ `autoroute announce` steers traffic in; ④ PE2 does the same for the way back.

The figure follows one tunnel coming up and one packet riding it. The numbers match the notes of the configuration
examples below. Rest the pointer on a number in the figure (or tap it on a phone) to see that part of the configuration.

:::walk
legend: "Top: tunnel-te1 comes up (Path goes down, Resv comes back). Bottom: a packet from CE1 to CE2 rides it. Blue numbers: the configuration blocks."
rows:
  - panel: PE1
    sub: headend
    items:
      - ref: 1
        head: "**The path** `destination 10.255.0.2`, `path-option 10 dynamic`"
        say: ["CSPF picks PE1 → P1 → P2 → PE2 and writes it into the ERO"]
      - ref: 2
        head: "**The bandwidth** `signalled-bandwidth 10000`"
        say: ["10 Mbps goes into the Path message"]
  - wire:
      - "[[Path  LABEL_REQUEST  ERO: P1 P2 PE2]] _downstream"
      - "[[SESSION_ATTRIBUTE  7/7  PE1_t1]] _priorities and name"
  - {node: P1, say: ["~Midpoint. No tunnel configuration", "~Removes itself from the ERO and passes Path on"]}
  - wire:
      - "[[Path  LABEL_REQUEST  ERO: P2 PE2]] _downstream"
      - "[[SESSION_ATTRIBUTE  7/7  PE1_t1]]"
  - {node: P2, say: ["~Midpoint. The same again"]}
  - wire:
      - "[[Path  LABEL_REQUEST  ERO: PE2]] _downstream"
      - "[[SESSION_ATTRIBUTE  7/7  PE1_t1]]"
  - {node: PE2, say: ["~Tail. Path ends here, and Resv starts back", "~Asks P2 for no label: implicit-null"]}
  - {wire: "[[Resv  LABEL implicit-null]] _upstream, PE2 → P2"}
  - {node: P2, say: ["~Assigns 24000. In 24000, out Pop"]}
  - {wire: "[[Resv  LABEL 24000]] _upstream, P2 → P1"}
  - {node: P1, say: ["~Assigns its own 24000. In 24000, out 24000"]}
  - {wire: "[[Resv  LABEL 24000]] _upstream, P1 → PE1"}
  - panel: PE1
    sub: headend, tunnel up
    items:
      - ref: 3
        head: "**Steer traffic in** `autoroute announce`"
        say: ["The tail and what is reached through it now use tunnel-te1"]
      - say: ["[[IP 172.16.1.1 → 172.16.2.1]] _arrives from CE1"]
      - ref: 3
        head: "**Route lookup for 172.16.2.1**"
        match:
          - ["172.16.2.0/24 via tunnel-te1", true, "taken → push 24000"]
  - {wire: "[[=24000]] [[IP → 172.16.2.1]] _to P1"}
  - {node: P1, say: ["~Swaps by the label: 24000 → 24000"]}
  - {wire: "[[=24000]] [[IP → 172.16.2.1]] _to P2"}
  - {node: P2, say: ["~Pops the label (PHP)"]}
  - {wire: "[[IP → 172.16.2.1]] _to PE2, no label"}
  - {node: PE2, say: ["~One IP lookup, then on to CE2"]}
  - aside: "Without ③"
    say: ["~The tunnel stays up and empty. CE1's packets follow the IGP as plain IP"]
  - aside: "Without ④ (no tunnel from PE2)"
    say: ["~The return traffic from CE2 follows the IGP"]
:::

PE1 gets the tunnel. Nothing is configured for it on P1, P2 or PE2: they act on the RSVP messages.

:::config fold PE1 — a tunnel to PE2, with traffic steered in by autoroute
interface tunnel-te1                       ## The tunnel interface; only the headend has it
 ipv4 unnumbered Loopback0                 ## ① Gives the tunnel the address of Loopback0
 destination 10.255.0.2                    ## ① The tail: PE2's Loopback0
 signalled-bandwidth 10000                 ## ② Requests 10 Mbps (the unit is kbps)
 autoroute announce                        ## ③ The tail and what is reached through it use the tunnel
 path-option 10 dynamic                    ## ① Option number 10; `dynamic` leaves the path to CSPF
:::

PE2 gets the same parts, with PE1 as the destination.

:::config fold PE2 — its own tunnel, for the way back
interface tunnel-te1                       ## ④ A separate tunnel, in the other direction
 ipv4 unnumbered Loopback0                 ## ④ Gives the tunnel the address of Loopback0
 destination 10.255.0.1                    ## ④ The tail is now PE1
 signalled-bandwidth 10000                 ## ④ Requests 10 Mbps
 autoroute announce                        ## ④ PE2's traffic for PE1 and beyond uses it
 path-option 10 dynamic                    ## ④ CSPF on PE2 computes this path
:::

:::drill xr-m15-3 xr-m15-10

### 3.2 Static routes and forwarding adjacency

For a static route, write the tunnel as the outgoing interface. This one sends only CE2's network into tunnel-te1.

:::config fold PE1 — one destination into the tunnel
router static
 address-family ipv4 unicast
  172.16.2.0/24 tunnel-te1                 ## Only this destination enters the tunnel; not advertised
 !
!
:::

For a forwarding adjacency, take `autoroute announce` out and configure both ends, each on its own tunnel.

:::config PE1 and PE2 — advertise the tunnel as an IS-IS link
interface tunnel-te1                       ## On PE1 and on PE2
 no autoroute announce                     ## IOS XR does not accept both on one tunnel
 forwarding-adjacency                      ## The tunnel becomes a link in the IGP
:::

With `autoroute announce` still in place, the commit fails (excerpt; the long lines are cut).

```console
% Failed to commit one or more configuration items during a pseudo-atomic operation. All changes made have bee
...
!!% Invalid or corrupt data was supplied to TE: Tunnel is autoroute announced. Forwarding adjacency and autoro
```

:::drill xr-m15-11 xr-m15-4

### 3.3 In IOS XE

IOS XE builds the same parts on an ordinary `Tunnel` interface, with `tunnel` in front of most lines. This is a tunnel from
P3 to PE2 on the same network.

:::config P3 — a TE tunnel on IOS XE
interface Tunnel1                                 ## An ordinary tunnel interface
 ip unnumbered Loopback0                          ## Gives the tunnel the address of Loopback0
 tunnel mode mpls traffic-eng                     ## Makes it a TE tunnel
 tunnel destination 10.255.0.2                    ## The tail: PE2's Loopback0
 tunnel mpls traffic-eng bandwidth 5000           ## Requests 5 Mbps (the unit is kbps)
 tunnel mpls traffic-eng path-option 10 dynamic   ## CSPF computes the path
 tunnel mpls traffic-eng autoroute announce       ## Steers traffic in
:::

The display has the same pieces, in a different arrangement (excerpt).

```console
P3#show mpls traffic-eng tunnels Tunnel1

Name: P3_t1                               (Tunnel1) Destination: 10.255.0.2
  Status:
    Admin: up         Oper: up     Path: valid       Signalling: connected
    path option 10, type dynamic (Basis for Setup, path weight 30)
...
  OutLabel : Ethernet0/1, 24002
  Next Hop : 10.0.35.3
  RSVP Signalling Info:
       Src 10.255.0.5, Dst 10.255.0.2, Tun_Id 1, Tun_Instance 1
    RSVP Path Info:
      My Address: 10.0.35.5   
      Explicit Route: 10.0.35.3 10.0.34.4 10.0.24.2 10.255.0.2 
```

| What | IOS XR | IOS XE |
|---|---|---|
| The interface | `interface tunnel-te1` | `interface Tunnel1` and `tunnel mode mpls traffic-eng` |
| Its address | `ipv4 unnumbered Loopback0` | `ip unnumbered Loopback0` |
| The tail | `destination <address>` | `tunnel destination <address>` |
| Bandwidth (kbps) | `signalled-bandwidth <kbps>` | `tunnel mpls traffic-eng bandwidth <kbps>` |
| The path | `path-option 10 dynamic` | `tunnel mpls traffic-eng path-option 10 dynamic` |
| autoroute | `autoroute announce` | `tunnel mpls traffic-eng autoroute announce` |
| Static route | `<prefix> tunnel-te1` under `router static` | `ip route <prefix> <mask> Tunnel1` |
| Forwarding adjacency | `forwarding-adjacency` | `tunnel mpls traffic-eng forwarding-adjacency` |

### 3.4 Reading the output

**`show mpls traffic-eng tunnels <number> detail`**: the headend's view of the tunnel (excerpt).

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail

Name: tunnel-te1  Destination: 10.255.0.2  Ifhandle:0x1c 
  Signalled-Name: PE1_t1
  Status:
    Admin:    up Oper:   up   Path:  valid   Signalling: connected

    path option 10,  type dynamic  (Basis for Setup, path weight 30)
...
    Bandwidth Requested: 10000 kbps  CT0
...
  Current LSP Info: 
    Instance: 2, Signaling Area: IS-IS CORE level-2
    In-use path-option: 10
...
    Outgoing Interface: GigabitEthernet0/0/0/0, Outgoing Label: 24000
    Router-IDs: local      10.255.0.1
                downstream 10.255.0.3
...
    Path Info:
      Outgoing:
        Explicit Route:
          Strict, 10.0.13.3
          Strict, 10.0.34.4
          Strict, 10.0.24.2
          Strict, 10.255.0.2
```

- `Admin`, `Oper`, `Path`, `Signalling`: all four must read up, valid and connected.
- `path weight 30`: the metric of the path CSPF chose.
- `Outgoing Label: 24000`: the label PE1 pushes, received in Resv from P1.
- `Explicit Route`: the ERO PE1 sends.

**`show rsvp session detail`**: the RSVP state on one router (excerpt from PE1).

```console
RP/0/RP0/CPU0:PE1#show rsvp session detail
SESSION: IPv4-LSP Addr: 10.255.0.2, TunID: 1, ExtID: 10.255.0.1
 PSBs: 1, RSBs: 1, Requests: 0
 LSPId: 2
 Tunnel Name: PE1_t1
  RSVP Path Info:
   InLabel: No intf, No label
   Incoming Address: Unknown
...
   Tspec: avg rate=10M, burst=1K, peak rate=10M
  RSVP Resv Info:
   OutLabel: GigabitEthernet0/0/0/0, 24000
...
   Fspec: avg rate=10M, burst=1K, peak rate=10M
```

- `SESSION`: the destination, tunnel ID and extended tunnel ID of section 2.2.
- `PSBs`, `RSBs`: the Path state and Resv state held for this session.
- `InLabel: No intf, No label`: PE1 is the headend, so nothing arrives on this tunnel from upstream.
- `OutLabel`: the label from Resv, and the interface it is used on.

**`show mpls forwarding`**: the labels in use. After 200 pings from CE1, P1 and P2 have counted the traffic. On PE1,
`Out Packets` in the tunnel detail still read 0 straight after the same pings, so look here, on the midpoints.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail | include Out
    Outgoing Interface: GigabitEthernet0/0/0/0, Outgoing Label: 24000
      Outgoing:
    Out Bytes: 0
    Out Packets: 0
RP/0/RP0/CPU0:P1#show mpls forwarding
Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes       
Label  Label       or ID              Interface                    Switched    
------ ----------- ------------------ ------------ --------------- ------------
24000  24000       TE: 1              Gi0/0/0/1    10.0.34.4       21068       
RP/0/RP0/CPU0:P2#show mpls forwarding
Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes       
Label  Label       or ID              Interface                    Switched    
------ ----------- ------------------ ------------ --------------- ------------
24000  Pop         TE: 1              Gi0/0/0/1    10.0.24.2       20392       
```

Once PE2 has a tunnel too, P1 and P2 carry one row per direction. Both rows read `TE: 1`: a tunnel ID is unique only per
headend, and these belong to PE1 and to PE2.

```console
RP/0/RP0/CPU0:P2#show mpls forwarding
Local  Outgoing    Prefix             Outgoing     Next Hop        Bytes       
Label  Label       or ID              Interface                    Switched    
------ ----------- ------------------ ------------ --------------- ------------
24000  Pop         TE: 1              Gi0/0/0/1    10.0.24.2       40824       
24001  24001       TE: 1              Gi0/0/0/0    10.0.34.3       22372       
```

**`traceroute`** from CE1: each hop shows the label the packet arrived with. P1 and P2 show 24000, and PE2 shows none,
because P2 has popped it.

```console
CE1#traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 2
Type escape sequence to abort.
Tracing the route to 172.16.2.1
VRF info: (vrf in name/id, vrf out name/id)
  1 172.16.1.254 2 msec
  2 10.0.13.3 [MPLS: Label 24000 Exp 0] 4 msec
  3 10.0.34.4 [MPLS: Label 24000 Exp 0] 3 msec
  4 10.0.24.2 3 msec
  5 172.16.2.1 7 msec
```

| Command | What to look at |
|---|---|
| `show mpls traffic-eng tunnels <number> detail` | The four status words, the path option, the outgoing label, the ERO |
| `show mpls traffic-eng tunnels brief` | Which tunnels this router sees, and in which role |
| `show rsvp session detail` | The session's identity, the Path and Resv state, the labels |
| `show mpls forwarding` | Incoming and outgoing labels, `Pop`, the bytes switched |
| `show mpls traffic-eng autoroute` | Which tunnels autoroute uses, per destination |
| `show route <prefix>` | Whether the next hop is the tunnel |
| `traceroute` from a CE | The path taken, and the label at each hop |

### 3.5 Pitfalls

- **One direction**: a tunnel carries traffic one way. Without PE2's own tunnel, the way back follows the IGP.
- **Up is not in use**: `Signalling: connected` says nothing about traffic. Something must steer packets in.
- **autoroute stays on the headend**: the LSP does not change, and no other router moves its traffic to the tunnel.
- **FA needs both ends**: with one side configured, the other routers do not use the link.
- **autoroute and FA together**: IOS XR rejects the commit. Take `autoroute announce` out first.
- **The FA metric**: the adjacency was advertised at 10 over a path of metric 30, and P1 began to share traffic through
  PE1. Check what the other routers do with the new link.
- **Equal label numbers**: the same number on two routers is two different labels. Follow them by router.
- **The headend's counter**: PE1's `Out Packets` read 0 just after traffic had passed. Confirm with `Bytes Switched` on
  a midpoint, or with a traceroute.

Do Task M15-2 in lab **XRT-18**. As the task starts, the core has the TE foundation of Task M15-1 and no tunnels.

<p class="tolab"><a href="/_learn?id=XRT-18">Open lab XRT-18 in the workspace</a> — <a href="g3-m15-practice-2.html">Task M15-2</a></p>

:::note
The output on this page was taken on a board with the same routers, links and addresses as XRT-18 (IOS XRv 9000 26.1.1
on PE1; IOS XRd 26.1.1 on P1, P2 and PE2; IOS XE 17.15, IOL, on P3, P4, CE1 and CE2), with 100 Mbps of reservable
bandwidth per link and the tunnel values shown here. The baseline traceroute in section 1.1 was taken before TE was
configured. The two long error lines in section 3.2 were recorded cut at 110 characters. The destination of the static
route in section 3.2 is an example: the recording of that test keeps the route's two output lines quoted in section 2.8
but not its prefix.
Forwarding adjacency was tested on IOS XR 26.1.1 with both IS-IS and OSPF, with the same result (one side only: no
change on P1; both sides: equal-cost paths on P1). Why PE1's `Out Packets` read 0 just after the pings was not
investigated; PE2's counter, read about a minute after its pings, had counted them.
Sources: MPLS Configuration Guide, ASR 9000, IOS XR 26.x, "Implementing MPLS-TE"; ASR 9000 MPLS Command Reference (TE and
RSVP: the refresh interval of 45 seconds and 4 missed refreshes, `autoroute announce`, `forwarding-adjacency`); the IOS XE
documents "MPLS TE Path Calculation and Setup" (16.12) and "Forwarding Adjacency" (16: both directions required, not
combined with autoroute); IOS MPLS Command Reference; RFC 2205 (RSVP, soft state, the suggested 30
second refresh, the message directions); RFC 3209 (RSVP-TE: LABEL_REQUEST, LABEL, ERO, SESSION_ATTRIBUTE, the LSP
tunnel session). All checked in November 2026.
The following come from measurements: the roles in the displays, the ERO shortening hop by hop, the labels and `Pop`,
`implicit-null` at the tail, the routes before and after autoroute, the unchanged LSP, the static route's output, the
rejected commit, and the FA adjacencies and routes.
On IOS XE 17.15 (IOL), the static route into `Tunnel1` was run and showed `directly connected, via Tunnel1`, and the
forwarding adjacency line was accepted, but its effect on other routers was not measured. Where the document and the device
differ: the IOS XE Forwarding Adjacency document says not to combine it with autoroute, yet this IOL accepted both lines on one
tunnel. How the two behave together was not tested, so this page follows the document.
Not measured: the RSVP refresh timers (the values are the documents'). No Cisco document was found that states
outright that autoroute is not advertised to other routers; that statement rests on the LSP and routes shown here.
:::
