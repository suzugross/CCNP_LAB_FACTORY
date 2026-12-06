# M15 — Fast Reroute

This page is about what happens to a TE tunnel when a link or a router on its path fails. Fast Reroute (FRR) sets up a
backup tunnel around the failure in advance, and the router next to the failure switches to it without waiting for the
head-end.

It is 3.2.c of the blueprint, and Task M15-5 of lab XRT-18 uses it. IGP extensions and CSPF are on
[The TE foundation](g0-m15-igp-cspf.html), RSVP and tunnels on [Building a tunnel](g2-m15-rsvp-tunnel.html), and explicit
paths, bandwidth and priority on [Choosing the path](g4-m15-constraints.html).

## 1. What it is good for

### 1.1 The problem: only the head-end can change a tunnel's path

The core of XRT-18 has six routers. The upper path, PE1 → P1 → P2 → PE2, has a metric of 10 on every link. The lower
path, PE1 → P3 → P4 → PE2, has 20 on every link, and P1─P3 and P2─P4 join the two at 10. On this page, tunnel-te1 on PE1
runs along the upper path to PE2 and carries the traffic from CE1 to CE2.

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.9, 1], label: "PE1 (head-end)"}
  P1: {at: [4, 0], label: "P1"}
  P2: {at: [6.6, 0], label: "P2"}
  P3: {at: [4, 2], label: "P3"}
  P4: {at: [6.6, 2], label: "P4"}
  PE2: {at: [8.7, 1], label: "PE2 (tail)"}
  CE2: {at: [10.6, 1], kind: host, label: "CE2"}
links:
  - {a: CE1, b: PE1}
  - {a: PE1, b: P1, label: "10.0.13.0/24\nmetric 10"}
  - {a: P1, b: P2, label: "10.0.34.0/24\nmetric 10"}
  - {a: P2, b: PE2, label: "10.0.24.0/24\nmetric 10"}
  - {a: PE1, b: P3, label: "10.0.15.0/24\nmetric 20"}
  - {a: P3, b: P4, label: "10.0.56.0/24\nmetric 20"}
  - {a: P4, b: PE2, label: "10.0.26.0/24\nmetric 20"}
  - {a: P1, b: P3, label: "10.0.35.0/24\nmetric 10"}
  - {a: P2, b: P4, label: "10.0.46.0/24\nmetric 10"}
  - {a: PE2, b: CE2}
:::

To P1, this LSP is a single forwarding entry: this label comes in, that label goes out, through that interface. When the
interface fails, the entry points at nothing. P1 cannot simply hand the packet to P3 instead, because the outgoing label
was allocated by P2 and means nothing at P3. The label is valid. Just not there.

PE1 computed this path and signaled it, and the routers in the middle hold only their own part of it. IS-IS will work out
new shortest paths, but a packet carrying this LSP's label follows the LSP, not the IGP.

### 1.2 What came before: waiting for the head-end

Without FRR, the repair is the head-end's job, in this order:

1. P1 detects that its interface towards P2 is down.
2. P1 reports the failure to PE1 in an RSVP PathErr message, and IS-IS floods the change as well.
3. PE1 runs CSPF again and looks for a path that avoids the failure.
4. PE1 signals a new LSP with RSVP, hop by hop, and moves the traffic onto it.

Until step 4 is done, PE1 goes on sending packets into the old LSP, and P1 has nowhere to put them. One link can also
carry LSPs from many head-ends, and each of them does steps 3 and 4 for itself. There is one failure, and as many repairs
as there are head-ends.

### 1.3 The answer: repair it right next to the failure

FRR moves the repair to the router right before the failure. This is **local repair**. The way around the failure is set
up beforehand as a **backup tunnel**. When the interface goes down, that router puts the LSP's packets into the backup
tunnel on its own, with no signaling and no path calculation at that moment.

- **Prepared in advance**: the backup tunnel is up before anything fails, and the switch is already in the forwarding
  table.
- **Decided locally**: only the router next to the failure acts. The head-end is told afterwards.
- **A stopgap**: the backup carries the traffic until the head-end has a new LSP on a proper path (section 2.6).

FRR is often quoted as "50 ms". RFC 4090 contains no such number; it says "10s of milliseconds". The 50 ms figure appears
in the IOS XE documentation, as something physical GE and POS interfaces support. This page makes no claim about
switchover time. It looks at the state and the labels instead.

## 2. How it works

This page follows one LSP, tunnel-te1 from PE1 to PE2 on the upper path. Sections 2.1 to 2.3 name the parts, sections 2.4
and 2.5 follow the labels, and section 2.6 is what happens after the switch.

### 2.1 PLR and MP

Local repair has two special routers. The **PLR** (Point of Local Repair) is the router just before the failure, where
the backup tunnel begins. The **MP** (Merge Point) is the router where the backup tunnel rejoins the protected LSP. In
between, the packets leave the LSP's path and travel inside the backup tunnel.

In the figure, the protected link is P1 to P2. P1 is the PLR, P2 is the MP, and the backup tunnel runs P1 → P3 → P4 → P2.

:::topo
nodes:
  PE1: {at: [0, 0], label: "PE1"}
  P1: {at: [2.4, 0], label: "P1 (PLR)"}
  P2: {at: [5.4, 0], label: "P2 (MP)"}
  PE2: {at: [7.8, 0], label: "PE2"}
  P3: {at: [2.4, 1.7], label: "P3"}
  P4: {at: [5.4, 1.7], label: "P4"}
links:
  - {a: PE1, b: P1, label: "protected LSP"}
  - {a: P1, b: P2, style: dashed, label: "protected link"}
  - {a: P2, b: PE2, label: "protected LSP"}
  - {a: P1, b: P3, label: "backup"}
  - {a: P3, b: P4, label: "backup tunnel"}
  - {a: P4, b: P2, label: "backup"}
:::

P3 and P4 know nothing about tunnel-te1. They forward the backup tunnel's label and nothing more. There is a tunnel inside
their tunnel, and it is none of their business.

### 2.2 NHOP and NNHOP: what is being protected

Where the backup ends decides what it protects. A backup that ends at the **next hop** (NHOP) goes around one link: this
is **link protection**. A backup that ends at the **next-next hop** (NNHOP) goes around the next router altogether: this
is **node protection**. An NNHOP backup survives a failure of the link as well, because it uses neither.

This page uses three backup tunnels.

| PLR | Protects | Kind | Backup tunnel | Path | MP |
|---|---|---|---|---|---|
| PE1 | The link PE1 → P1 | NHOP | tunnel-te101 | PE1 → P3 → P1 | P1 |
| P1 | The link P1 → P2 | NHOP | tunnel-te102 | P1 → P3 → P4 → P2 | P2 |
| PE1 | The node P1 | NNHOP | tunnel-te104 | PE1 → P3 → P4 → P2 | P2 |

A backup must not use what it protects, which is why all three have explicit paths. Left to a dynamic path, tunnel-te104
would take the shortest way from PE1 to P2, and that goes through P1. A backup through the router it protects fails at
the exact moment it is needed.

The head-end states what it wants in the SESSION_ATTRIBUTE object of its Path message: *local protection desired*, and
*node protection desired* on top of that. These are requests. What a PLR actually gives depends on the backup tunnels
configured on it: P1 here has only an NHOP backup, so a tunnel that asked for node protection gets link protection there.

The tail has no such protection. If PE2 itself fails, there is no router beyond it for a backup to end at.

### 2.3 Facility backup: one backup for many LSPs

RFC 4090 defines two ways of building backups. In **facility backup**, one bypass tunnel protects many LSPs that leave
through the same interface. In **one-to-one backup**, the PLR builds a separate backup LSP for each protected LSP.

IOS XR supports only facility backup, and this page uses it. One-to-one backup and auto-tunnel, which builds backup tunnels
automatically, are in the [Appendix](g8-m15-appendix.html).

Many LSPs fit in one backup because of the label stack. The backup tunnel has one label of its own on top, and each LSP
keeps its own label underneath. P3 and P4 look only at the top label, so protecting one more LSP adds nothing to what they
hold. They carry more traffic and learn nothing new.

Mind one pair of names. The IOS XR configuration guide also has **1:1 path protection**, which is a standby LSP protecting
a tunnel from end to end. It is not the one-to-one backup of RFC 4090, which is local repair. The names are close and the
mechanisms are not.

### 2.4 The labels, hop by hop: link protection

Follow a packet from CE1 to CE2, with P1 as the PLR and the link from P1 to P2 as the failure. Before the failure, the LSP
uses one label per link: PE1 sends 24004 to P1, P1 swaps it to 24000 (the label P2 allocated), and P2, the hop before the
tail, removes it (PHP).

When the link fails, P1 does two things to each packet. It **swaps** 24004 to 24000, exactly as before, because 24000 is
the label the MP expects. Then it **pushes** the backup tunnel's label, 19, allocated by P3, on top. In the figure, the
label on the left of each stack is the top one.

:::topo
nodes:
  PE1: {at: [0, 0], label: "PE1"}
  P1: {at: [2.6, 0], label: "P1 (PLR)"}
  P2: {at: [5.8, 0], label: "P2 (MP)"}
  PE2: {at: [8.4, 0], label: "PE2"}
  P3: {at: [2.6, 1.8], label: "P3"}
  P4: {at: [5.8, 1.8], label: "P4"}
links:
  - {a: PE1, b: P1, label: "24004"}
  - {a: P1, b: P2, style: dashed, label: "× down"}
  - {a: P2, b: PE2, label: "IP"}
  - {a: P1, b: P3, label: "19 | 24000"}
  - {a: P3, b: P4, label: "20 | 24000"}
  - {a: P4, b: P2, label: "24000"}
:::

P3 swaps the top label from 19 to 20. P4 is the hop before the end of the backup tunnel, so it removes the top label
(PHP). P2 then receives 24000, the same label as ever, on a different interface, and carries on as usual. P2 receives the
label it was expecting, from a direction it was not.

This works without extra signaling when the MP's label space is global to the router, so that 24000 means the same thing
whichever interface it arrives on. If the MP uses per-interface label spaces, RFC 4090 has the PLR send Path through the
bypass tunnel before the failure, to learn the label to use.

### 2.5 The labels for node protection: the next-next hop's label

Node protection is harder for the PLR. Now PE1 is the PLR, P1 is the router being skipped, and the MP is P2. The label PE1
normally sends was allocated by P1, and P2 has no use for it. PE1 needs the label that P2 allocated for this LSP, and an
ordinary Resv message gives each router only the label of its own next hop.

The answer is the **Record Route object** (RRO). For an LSP that requests local protection, the head-end sets the *label
recording desired* flag in SESSION_ATTRIBUTE, and each router records its incoming label in the RRO of the Resv message on
its way upstream. PE1 reads P2's entry and has the label. On this board, `fast-reroute` under the tunnel was enough; no
`record-route` line is configured.

PE1 then does the same two things with other values: it puts P2's label on the packet instead of P1's, and pushes the
label of tunnel-te104 on top. The path of tunnel-te104 is PE1 → P3 → P4 → P2, so the packet leaves PE1 for **P3** first.

:::topo
nodes:
  PE1: {at: [0, 0], label: "PE1 (PLR)"}
  P1: {at: [2.6, 0], label: "P1 (× down)"}
  P2: {at: [5.8, 0], label: "P2 (MP)"}
  PE2: {at: [8.4, 0], label: "PE2"}
  P3: {at: [2.6, 1.8], label: "P3"}
  P4: {at: [5.8, 1.8], label: "P4"}
links:
  - {a: PE1, b: P1, style: dashed, label: "×"}
  - {a: P1, b: P2, style: dashed, label: "×"}
  - {a: P2, b: PE2, label: "IP"}
  - {a: PE1, b: P3, label: "te104 | 24004"}
  - {a: P3, b: P4, label: "te104 | 24004"}
  - {a: P4, b: P2, label: "24004"}
:::

P3 swaps the top label. P4 is the hop before the end of the backup tunnel, so it removes the top label (PHP). P2 receives
the label it allocated for this LSP, from the P4 side. P1 is skipped, and so is its label. In the figure, `te104` stands
for the label P3 allocated for tunnel-te104.

In the next output, `24000` under `Out Intf` is the label PE1 normally sends to P1, and `24004` under `FRR Intf` is P2's
label. The numbers differ from section 2.4 because labels change whenever an LSP is signaled again.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng fast-reroute database
Tunnel head FRR information:
Tunnel       Out Intf : Label   FRR Intf : Label   Status 
------------ ------------------ ------------------ -------
tt1          Gi0/0/0/0:24000    tt104:24004        Ready  
```

### 2.6 After the switch: the PLR reports, the head-end re-signals

The backup tunnel is a stopgap. CSPF did not choose it for this LSP, and the backups on this page reserve no bandwidth. So
after switching, the PLR tells the head-end with a PathErr message: error code 25 (Notify), sub-code 3 (Tunnel locally
repaired). The LSP stays up. It is an error message whose content is that the error has been dealt with.

While the backup is in use, the PLR keeps the LSP's RSVP state alive by sending its Path messages through the backup tunnel
to the MP. The head-end, once told, tries to establish a new LSP that avoids the failure and moves the traffic onto it
(reoptimization is on [Choosing the path](g4-m15-constraints.html)).

If no other path exists, the LSP stays on the backup. In the next output, the only path option of tunnel-te1 is an explicit
path through the failed link. The tunnel is still `Oper: up`, `No path to destination` is the result of the path
calculation, and the PathErr came from P1 (10.0.13.3).

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels 1 detail
...
    Admin:    up Oper:   up   Path:  valid   Signalling: connected
...
      Info: No path to destination, 10.255.0.2 (unknown, Flags: 0)
...
    Last Signalled Error : Mon Nov 23 10:17:27 2026
      Info: [34] PathErr(25,3)-(Error: notify (25), Suberror: local repair (3)) at 10.0.13.3
...
    Fast Reroute: Enabled, Protection Desired: Node
...
```

## 3. The IOS XR configuration

### 3.1 The FRR configuration

The configuration is five blocks on two routers. ① PE1 asks for protection on the tunnel. ② P1 builds its backup tunnel,
and ③ attaches it to the interface it protects. ④ PE1 builds its own backup tunnel, and ⑤ attaches it. ①②③ act on the
link failure that the figure follows; ④⑤ are the node protection of section 2.5.

The top half of the figure is a packet before the failure, and the bottom half is the same packet while P1's link to P2 is
down. The numbers match the notes of the configuration examples below. Rest the pointer on a number in the figure (or tap
it on a phone) to see that part of the configuration.

:::walk
legend: "Top half: a packet from CE1 to CE2 on tunnel-te1, before the failure. Bottom half: the same packet from P1 onwards, while P1's link to P2 is down. The top of the label stack is on the left. Orange: the backup tunnel's label. Blue numbers: the configuration blocks."
rows:
  - {node: CE1, kind: host, say: ["~Sends to CE2"]}
  - {wire: "[[IP → 172.16.2.1]]"}
  - panel: PE1
    sub: the head-end
    items:
      - ref: 1
        head: "**Ask for protection** `fast-reroute protect node`"
        say: ["The Path message carries local protection and node protection desired"]
      - ref: 4
        head: "**Its own backup** `interface tunnel-te104`"
        say: ["PE1 → P3 → P4 → P2, around P1. Up before anything fails"]
      - ref: 5
        head: "**Attach it** `backup-path tunnel-te 104`"
        say: ["Under Gi0/0/0/0. For a failure of the link to P1 or of P1 itself"]
  - {wire: "[[=24004]] [[IP → 172.16.2.1]] _PE1 → P1"}
  - panel: P1
    sub: the PLR for the link to P2, before the failure
    items:
      - ref: 2
        head: "**The backup tunnel** `interface tunnel-te102`"
        say: ["P1 → P3 → P4 → P2, around the link. Up before anything fails"]
      - ref: 3
        head: "**Attach it** `backup-path tunnel-te 102`"
        say: ["Under Gi0/0/0/1. The status is `Ready`"]
      - say: ["~Swaps 24004 to 24000 and sends it out of Gi0/0/0/1"]
  - {wire: "[[=24000]] [[IP → 172.16.2.1]] _P1 → P2"}
  - {node: P2, say: ["~The hop before PE2, so it removes the label"]}
  - {wire: "[[IP → 172.16.2.1]] _P2 → PE2"}
  - {node: PE2, say: ["~On to CE2"]}
  - aside: "P1's Gi0/0/0/1 goes down"
    say: ["~From here on, the same packet arriving at P1"]
    gap: 14
  - panel: P1
    sub: the PLR, while Gi0/0/0/1 is down
    items:
      - say: ["[[=24004]] [[IP → 172.16.2.1]] _from PE1, as before"]
      - ref: 3
        head: "**Forward label 24004**"
        match:
          - ["Gi0/0/0/1:24000", false, "the interface is down"]
          - ["tt102:24000", true, "taken → `Active`"]
        then: ["→ swaps 24004 to 24000, the label P2 expects", "→ pushes 19, the label of tunnel-te102"]
  - {wire: "[[!19]] [[=24000]] [[IP → 172.16.2.1]] _P1 → P3"}
  - {node: P3, say: ["~Knows only the backup tunnel. Swaps 19 to 20"]}
  - {wire: "[[!20]] [[=24000]] [[IP → 172.16.2.1]] _P3 → P4"}
  - {node: P4, say: ["~The hop before P2 on the backup, so it removes the top label"]}
  - {wire: "[[=24000]] [[IP → 172.16.2.1]] _P4 → P2, on a different interface"}
  - {node: P2, say: ["~The MP. The label it expects, so it removes it as usual"]}
  - {wire: "[[IP → 172.16.2.1]] _P2 → PE2"}
  - {node: PE2, say: ["~On to CE2"]}
  - aside: "When PE1 is the PLR (④⑤: P1 itself fails)"
    say: ["~PE1 sends P2's label instead of P1's, with tunnel-te104's label on top", "~P2's label comes from the RRO (section 2.5)"]
  - aside: "Without ③"
    say: ["~tunnel-te102 is up but attached to nothing → the LSP is not protected", "~The packets are lost until PE1 has signaled a new LSP"]
:::

On PE1, the tunnel asks for protection. `fast-reroute` alone requests local protection, and `protect node` adds the request
for node protection.

:::config fold PE1 — request FRR with node protection on the protected tunnel
interface tunnel-te1              ## ① The protected tunnel
 fast-reroute protect node        ## ① Ask for local protection and node protection
!
:::

P1 gets an explicit path around the link, a backup tunnel on that path, and a line that ties the tunnel to the protected
interface. The backup has no `signalled-bandwidth`, so it reserves no bandwidth.

:::config fold P1 — protect the link to P2 with a backup through P3 and P4
explicit-path name BK-NHOP-P2                          ## ② The way around the link
 index 10 next-address strict ipv4 unicast 10.0.35.5   ## P3
 index 20 next-address strict ipv4 unicast 10.0.56.6   ## P4
 index 30 next-address strict ipv4 unicast 10.0.46.4   ## P2, on its interface towards P4
!
interface tunnel-te102                                 ## ② The backup tunnel
 ipv4 unnumbered Loopback0
 destination 10.255.0.4                                ## Ends at P2, the next hop of the LSP (NHOP)
 path-option 10 explicit name BK-NHOP-P2               ## Follows the path above
!
mpls traffic-eng
 interface GigabitEthernet0/0/0/1                      ## ③ The protected interface: the LSP leaves through it
  backup-path tunnel-te 102                            ## ③ If this interface fails, use tunnel-te102
 !
!
:::

PE1 gets the same three things, but its backup ends at P2, beyond P1.

:::config fold PE1 — protect the node P1 with a backup through P3 and P4
explicit-path name BK-NNHOP-P2                         ## ④ The way around P1
 index 10 next-address strict ipv4 unicast 10.0.15.5   ## P3
 index 20 next-address strict ipv4 unicast 10.0.56.6   ## P4
 index 30 next-address strict ipv4 unicast 10.0.46.4   ## P2, on its interface towards P4
!
interface tunnel-te104                                 ## ④ The backup tunnel
 ipv4 unnumbered Loopback0
 destination 10.255.0.4                                ## Ends at P2, the next-next hop of the LSP (NNHOP)
 path-option 10 explicit name BK-NNHOP-P2              ## Follows the path above
!
mpls traffic-eng
 interface GigabitEthernet0/0/0/0                      ## ⑤ The protected interface, towards P1
  backup-path tunnel-te 104                            ## ⑤ If this interface or P1 fails, use tunnel-te104
 !
!
:::

To protect only the link from PE1 to P1, the backup ends at P1 instead. The form is the same; only the destination and the
path change.

:::config fold PE1 — protect only the link to P1
explicit-path name BK-NHOP-P1                          ## The way around the link
 index 10 next-address strict ipv4 unicast 10.0.15.5   ## P3
 index 20 next-address strict ipv4 unicast 10.0.35.3   ## P1, on its interface towards P3
!
interface tunnel-te101                                 ## The backup tunnel
 ipv4 unnumbered Loopback0
 destination 10.255.0.3                                ## Ends at P1, the next hop of the LSP (NHOP)
 path-option 10 explicit name BK-NHOP-P1
!
mpls traffic-eng
 interface GigabitEthernet0/0/0/0
  backup-path tunnel-te 101                            ## In place of tunnel-te104
 !
!
:::

:::drill xr-m15-8 xr-m15-9

### 3.2 The same on IOS XE

IOS XE has the same three parts under different names. The example is P3 with an LSP running PE1 → P3 → P4 → PE2: P3 is
the PLR, and it protects its link to P4 with a backup through P1 and P2.

:::config P3 (IOS XE) — protect the link to P4 with a backup through P1 and P2
ip explicit-path name BK-NHOP-P4 enable       ## The way around the link
 next-address 10.0.35.3                       ## P1
 next-address 10.0.34.4                       ## P2
 next-address 10.0.46.6                       ## P4, on its interface towards P2
!
interface Tunnel103                           ## The backup tunnel
 ip unnumbered Loopback0
 tunnel mode mpls traffic-eng
 tunnel destination 10.255.0.6                ## Ends at P4, the next hop of the LSP (NHOP)
 tunnel mpls traffic-eng path-option 10 explicit name BK-NHOP-P4
!
interface Ethernet0/2                         ## The protected interface
 mpls traffic-eng backup-path Tunnel103       ## If this interface fails, use Tunnel103
!
:::

| What it does | IOS XR | IOS XE |
|---|---|---|
| Request FRR on the tunnel | `fast-reroute` | `tunnel mpls traffic-eng fast-reroute` |
| Request node protection too | `fast-reroute protect node` | `tunnel mpls traffic-eng fast-reroute node-protect` |
| The backup tunnel | `interface tunnel-te<n>` | `interface Tunnel<n>` with `tunnel mode mpls traffic-eng` |
| Attach it to the protected interface | `mpls traffic-eng` → `interface <IF>` → `backup-path tunnel-te <n>` | `interface <IF>` → `mpls traffic-eng backup-path Tunnel<n>` |
| See the state | `show mpls traffic-eng fast-reroute database` | `show mpls traffic-eng fast-reroute database` |

The database has the same content in a different layout, and the status is in lower case.

```console
P3#show mpls traffic-eng fast-reroute database
P2P Headend FRR information:
Protected tunnel               In-label Out intf/label   FRR intf/label   Status
---------------------------    -------- --------------   --------------   ------

P2P LSP midpoint frr information:
LSP identifier                 In-label Out intf/label   FRR intf/label   Status
---------------------------    -------- --------------   --------------   ------
10.255.0.1 1 [30]              20       Et0/2:16         Tu103:16         ready 
...
```

### 3.3 Reading the output

**`show mpls traffic-eng fast-reroute database`**: one line per protected LSP. The columns, from the left, are the LSP
identifier (source, tunnel ID and `[LSP ID]`), `In-label`, `Out Intf : Label`, `FRR Intf : Label` and `Status`. The next
two outputs are the same LSP on P1, before the failure and during it.

```console
RP/0/RP0/CPU0:P1#show mpls traffic-eng fast-reroute database
...
10.255.0.1 1 [34]                24004    Gi0/0/0/1:24000    tt102:24000        Ready  
RP/0/RP0/CPU0:P1#show mpls traffic-eng fast-reroute database
...
10.255.0.1 1 [34]                24004    tt102:24000                           Active 
```

- `Ready`: the backup is prepared and not in use. `FRR Intf : Label` shows where the packets would go: into tunnel-te102,
  with 24000 underneath.
- `Active`: the packets are on the backup. The physical interface has gone from the line, and `tt102:24000` has moved into
  the `Out Intf : Label` column.

**`show mpls traffic-eng tunnels protection`**: the same facts per LSP, with more detail. The first part is PE1 with the
NNHOP backup, and the second is P1 with the NHOP backup. They were taken at different times from the output above, so the
labels differ.

```console
RP/0/RP0/CPU0:PE1#show mpls traffic-eng tunnels protection
PE1_t1 Tunnel Id: 1 
  LSP Head, Admin: up, Oper: up
  Src: 10.255.0.1, Dest: 10.255.0.2, Instance: 31
  Fast Reroute Protection: Requested
    Outbound: FRR Ready
     Backup tunnel-te104 to LSP nnhop
      tunnel-te104: out i/f: GigabitEthernet0/0/0/1
     LSP signalling info:
      Original: out i/f: GigabitEthernet0/0/0/0, label:  24000, nhop: 10.0.13.3
      With FRR: out i/f: tunnel-te104, label:  24004
     LSP bw: 10000 kbps, Backup level: any-class unlimited, type: CT0 
...
RP/0/RP0/CPU0:P1#show mpls traffic-eng tunnels protection
PE1_t1 Tunnel Id: 1 
  LSP Midpoint, signaled, connection up
  Src: 10.255.0.1, Dest: 10.255.0.2, Instance: 26
  Fast Reroute Protection: Requested
    Inbound: FRR Inactive
     LSP signalling info:
      Original: in i/f: GigabitEthernet0/0/0/0, label:  24004, phop: 10.0.13.1
    Outbound: FRR Ready
     Backup tunnel-te102 to LSP nhop
      tunnel-te102: out i/f: GigabitEthernet0/0/0/2
     LSP signalling info:
      Original: out i/f: GigabitEthernet0/0/0/1, label:  24004, nhop: 10.0.34.4
      With FRR: out i/f: tunnel-te102, label:  24004
     LSP bw: 10000 kbps, Backup level: any-class unlimited, type: CT0 
...
```

- `Fast Reroute Protection: Requested`: the head-end asked for FRR. `None` means it did not.
- `Outbound: FRR Ready`: this router is a PLR for this LSP, with a backup ready.
- `Backup tunnel-te104 to LSP nnhop`: which backup, and what kind (`nhop` or `nnhop`).
- `Original` and `With FRR`: the label without a failure and the label kept under the backup. With `nnhop` they differ,
  because `With FRR` is P2's label. With `nhop` they are the same. On P1, the incoming and outgoing labels also happen to
  share the number 24004; they were allocated by different routers.
- `Backup level: any-class unlimited`: the default when `backup-bw` is not configured, meaning any class type and no
  bandwidth limit. It is not a reservation: this backup reserves nothing.

**A traceroute during the failure**: the database says the backup is `Active`, and a traceroute from CE1 shows packets on
it. Each hop shows the labels of the packet as that router received it, top label first. The first run is before the
failure, and the second is during it.

```console
CE1#traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 1
...
  1 172.16.1.254 2 msec
  2 10.0.13.3 [MPLS: Label 24004 Exp 0] 3 msec
  3 10.0.34.4 [MPLS: Label 24000 Exp 0] 3 msec
  4 10.0.24.2 3 msec
  5 172.16.2.1 3 msec
CE1#traceroute 172.16.2.1 source 172.16.1.1 probe 1 timeout 1
...
  1 172.16.1.254 2 msec
  2 10.0.13.3 [MPLS: Label 24004 Exp 0] 3 msec
  3 10.0.35.5 [MPLS: Labels 19/24000 Exp 0] 3 msec
  4 10.0.56.6 [MPLS: Labels 20/24000 Exp 0] 3 msec
  5 10.0.46.4 [MPLS: Label 24000 Exp 0] 4 msec
  6 10.0.24.2 3 msec
  7 172.16.2.1 4 msec
```

- Hop 2 is P1 in both runs, with 24004. Nothing before the PLR has changed.
- Hop 3 (`10.0.35.5`, P3): `Labels 19/24000` is the backup tunnel's label over the label P2 expects.
- Hop 4 (`10.0.56.6`, P4): `Labels 20/24000`. P3 swapped only the top label.
- Hop 5 (`10.0.46.4`, P2 on its interface towards P4): `Label 24000`. P4 removed the top label, and P2 received the same
  label as before the failure.

| Command | What to look at |
|---|---|
| `show mpls traffic-eng fast-reroute database` | `Ready` or `Active`, and the labels on the normal and backup paths |
| `show mpls traffic-eng tunnels protection` | Whether FRR is requested, which backup, `nhop` or `nnhop`, `Original` and `With FRR` |
| `show mpls traffic-eng tunnels <n> detail` | At the head-end: `Protection Desired`, and the PathErr in `Last Signalled Error` |
| `traceroute` from CE1 during a failure | The two-label stack on the backup path |

### 3.4 Pitfalls

- **A backup that uses what it protects**: a dynamic path from PE1 to P2 goes through P1 (section 2.2). Give the backup an
  explicit path.
- **The wrong interface**: `backup-path` goes on the PLR, under the interface the protected LSP leaves through. Under the
  backup tunnel's own outgoing interface, it does nothing for this LSP.
- **Half the configuration**: a tunnel without `fast-reroute` shows `Fast Reroute Protection: None`, whatever backups exist.
  `fast-reroute` with no `backup-path` on the PLR has no backup to use.
- **`protect node` does not build a backup**: it is a request. If the backup ends at the next hop, the output says
  `to LSP nhop`, and the next router is not protected.
- **`Ready` is not a test**: it means the backup is prepared. To see traffic on it, fail the interface and read `Active`
  and the labels on a traceroute.
- **Failing a link in this lab**: stopping a link in CML does not bring down the IOS XR interfaces of these virtual
  routers, so FRR never sees a failure. Use `shutdown` on the PLR's own interface.

### 3.5 Compared with SR's TI-LFA

[TI-LFA](a2-m10-ti-lfa.html) solves the same problem with the same idea: the router next to the failure switches to a path
prepared in advance. The difference is where that path lives.

| | RSVP-TE FRR | SR TI-LFA |
|---|---|---|
| The backup is | A tunnel signaled with RSVP | A label stack the PLR computes from the IGP |
| State on the repair path | P3 and P4 hold RSVP state for the backup tunnel | None for the repair |
| What you configure | On each PLR, a backup tunnel for each protected interface | On each interface, two lines under IS-IS |
| What it protects | LSPs that asked for FRR and have a suitable backup | Destinations in the IGP |
| The repair path | The path of the backup tunnel, as you wrote it | The post-convergence path |

RSVP-TE keeps state for every tunnel on every router along it, and in return you decide the path of the backup yourself.
TI-LFA keeps no state on the repair path and leaves the path to the IGP. Both switch at the PLR, and neither can switch
before the failure has been [detected](a2-m10-ti-lfa.html#s3).

Lab **XRT-18** has Task M15-5. In the initial state of the lab, no FRR or backup tunnel is configured anywhere.

<p class="tolab"><a href="/_learn?id=XRT-18&amp;step=m15t5">Open Task M15-5 in the workspace</a> — <a href="g7-m15-practice-4.html">The task</a></p>

:::note
The labels in section 2.4 and the outputs in sections 2.5, 2.6, 3.2 and 3.3 were taken on a test board with the same names
and addresses as XRT-18 (PE1 is IOS XRv 9000 26.1.1; P1, P2 and PE2 are IOS XRd 26.1.1; P3, P4, CE1 and CE2 are IOS XE
17.15 on IOL). Labels change when an LSP is signaled again, so the numbers differ between outputs.
Failures were made with `shutdown` on the PLR's own interface, because stopping a link in CML does not bring down the
IOS XR interfaces of this virtual platform. Detection differs from a real break, so this page gives no switchover times.
Labels during a failure were read with P1 (IOS XRd), PE1 (IOS XRv 9000) and P3 (IOS XE) as the PLR. The IOS XE head-end
command (`tunnel mpls traffic-eng fast-reroute node-protect`) was accepted by the CLI, but an IOS XE head end was not
failed over on this board.
Sources: RFC 4090 (facility and one-to-one backup, PLR, MP, NHOP and NNHOP, label recording and the RRO, the global label
space of the MP, Path messages through the bypass tunnel, the Notify PathErr, "10s of milliseconds"). RFC 3209. MPLS
Configuration Guide for Cisco ASR 9000 Series Routers, IOS XR 7.11.x and 26.x, "Implementing MPLS Traffic Engineering"
(only the Facility method, the requirements of a backup tunnel, the head-end's new LSP, path protection). MPLS Command
Reference for Cisco ASR 9000 Series Routers (`fast-reroute`, `backup-path`, the default of `backup-bw`). MPLS Configuration Guide, Cisco IOS XE 17.x,
"MPLS Traffic Engineering—Fast Reroute Link and Node Protection" (the commands, many-to-one protection, the RRO, 50 ms on
physical GE and POS interfaces). All checked in November 2026.
With no other path, an LSP stayed on the backup with traffic passing for the 104 seconds it was watched, although the device
shows `Path-invalidation timeout: 10000 msec (default), Action: Tear (default)`. Longer was not measured.
Where the documents are silent: neither the IOS XRd nor the IOS XRv 9000 release notes describe FRR individually.
:::
