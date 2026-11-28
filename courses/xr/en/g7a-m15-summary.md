# M15 — Summary: the parts and how they fit

TE brought in many parts, but what happens falls into an order: spread the information, compute a path, build it, put
packets on it, keep it, repair it when it breaks. This page follows one tunnel and puts the parts back in that order.

## 1. The picture

The figure follows tunnel-te1, on the top path from PE1 to PE2, from its creation until it has come through a failure.
The circled numbers give the order of events. A number next to a router's name is something that happens inside that
router.

:::topo
nodes:
  CE1: {at: [0, 1], kind: host, label: "CE1"}
  PE1: {at: [1.9, 1], label: "PE1 (② ⑤ ⑥ ⑨)"}
  P1: {at: [4, 0], label: "P1 = PLR (⑦ ⑧)"}
  P2: {at: [6.6, 0], label: "P2 = MP"}
  P3: {at: [4, 2], label: "P3"}
  P4: {at: [6.6, 2], label: "P4"}
  PE2: {at: [8.7, 1], label: "PE2 (tail)"}
  CE2: {at: [10.6, 1], kind: host, label: "CE2"}
links:
  - {a: CE1, b: PE1}
  - {a: PE1, b: P1, label: "③ Path →\n← ④ Resv"}
  - {a: P1, b: P2, style: dashed, label: "③ ④\n× ⑦ fails here"}
  - {a: P2, b: PE2, label: "③ ④"}
  - {a: PE1, b: P3}
  - {a: P3, b: P4, label: "⑦ backup"}
  - {a: P4, b: PE2}
  - {a: P1, b: P3, label: "⑦"}
  - {a: P2, b: P4, label: "⑦"}
  - {a: PE2, b: CE2}
frames:
  - {label: "① IS-IS spreads each link's TE information to all routers", nodes: [PE1, P1, P2, P3, P4, PE2]}
:::

Until the path exists:

- ① Each router uses IS-IS to spread the bandwidth, TE metric and color of the links in its outgoing direction. Every
  router collects them into its TE topology.
- ② PE1 runs CSPF. It removes the links that do not meet the constraints and takes the shortest path through the rest.
- ③ PE1's Path message travels downstream along the path written in the ERO.
- ④ PE2's Resv comes back upstream along the same path, reserving bandwidth and handing out a label at each hop.

Putting packets on it, and keeping it:

- ⑤ On PE1, autoroute, a static route or FA steers traffic into the tunnel.
- ⑥ When bandwidth runs short, priority decides who gives way. Later, reoptimization builds a new LSP and only then
  removes the old one.

When the link from P1 to P2 fails:

- ⑦ P1, the PLR, switches to the backup tunnel without waiting for the headend. It swaps to the label that P2, the MP,
  expects, and pushes the backup tunnel's label on top.
- ⑧ P1 tells PE1 with a PathErr (Notify, local repair). The LSP stays up.
- ⑨ PE1 builds a new LSP that avoids the failure and moves the traffic to it. If there is no other path, the LSP stays
  on the backup.

## 2. Four questions

**Who decides the path?** Only the headend. The routers along the way follow the ERO and compute nothing. The headend
reads the bandwidth the IGP advertised, so if a change that crossed no threshold has not arrived yet, it computes with
the old value.

**Is a tunnel that is up carrying packets?** Not necessarily. `Signalling: connected` speaks only for the tunnel, and
putting traffic in takes separate configuration. To check, look at the next hop of the route, `Bytes Switched` on a
midpoint, and the labels in a traceroute from the CE. An open road says nothing about cars.

**When bandwidth runs short, who gives way?** An existing LSP is pushed out when the setup number of a new LSP is lower
than the existing LSP's hold number. Priority 0 is the highest. A tunnel pushed out stays down until a path with room
appears.

**When something breaks, who moves first?** The PLR, right before the failure. The headend hears about it afterwards.
`Ready` says the backup is prepared. Whether it actually carries traffic is not known until an interface is brought down
and `Active` and the traceroute labels are read.

## 3. How the parts connect

From the top down, what one part produces is what the next one works from.

| Part | Which routers | Takes | Produces |
|---|---|---|---|
| [IGP extensions](g0-m15-igp-cspf.html) (IS-IS TLV 22, OSPF Type 10) | All routers | Each link's bandwidth, TE metric and color | The TE topology |
| [Constraints](g4-m15-constraints.html) (explicit path, bandwidth, affinity) | Headend | The tunnel's configuration | The links CSPF removes, the hops to take |
| [Priority](g4-m15-constraints.html#s2-5) | Set at the headend, compared by routers on the path | Setup and hold numbers | Which unreserved value CSPF reads, and who gives way |
| [CSPF](g0-m15-igp-cspf.html#s2-5) | Headend | The TE topology and the constraints | A list of hops (the ERO) |
| [RSVP](g2-m15-rsvp-tunnel.html) | All routers on the path | The ERO and the requested bandwidth | Reservations and a label at each hop |
| [Tunnel](g2-m15-rsvp-tunnel.html#s2-1) | Configured on the headend only | The result of RSVP | A one-way LSP |
| [The three steering methods](g2-m15-rsvp-tunnel.html#s2-6) (autoroute, static route, FA) | Headend for autoroute and static routes, both ends for FA | A tunnel that is up | Routes that point into the tunnel |
| [Reoptimization](g4-m15-constraints.html#s2-6) | Headend | The current TE topology | A new LSP on a better path (make-before-break) |
| [FRR](g6-m15-frr.html) | PLR | A backup tunnel built in advance | A detour until a new LSP exists |

In this table, only the headend normally changes a path. FRR is the exception: during a failure, and only then, the
neighboring PLR changes where the packets go.

## 4. Easy to mix up

- **autoroute and FA.** autoroute is a matter for the headend alone: the LSP does not change and no other router knows.
  FA advertises the tunnel as an IGP link, and other routers' SPF uses it too. FA is needed on both ends; with one side
  only, other routers do not use it. IOS XR refuses to commit both on one tunnel.
- **NHOP and NNHOP.** A backup ending at the NHOP goes around the link; one ending at the NNHOP goes around the next
  router as well. With an NNHOP backup, the PLR swaps to the next-next router's label, which it learns from the RRO.
  `protect node` is a request and builds no backup. If the PLR has only an NHOP backup, a tunnel that asked for node
  protection gets link protection there.
- **Setup and hold.** Setup is how strongly an LSP pushes others out when it is built; hold is how firmly it stays once
  it is up. For both, the lower number is the stronger, and a setup number lower than the hold number is refused by
  both IOS XR and IOS XE.
- **The default mask.** A tunnel with no affinity configured still has `0x0/0xffff`, and avoids links with a color in
  the low 16 bits. Paint a link with a low bit for the sake of one tunnel, and the default tunnels move too. To leave
  the other tunnels on the link, use a bit outside the default mask, and put that bit only in the mask of the tunnels
  that should avoid it.
- **TE metric and IGP metric.** CSPF adds up the TE metric by default, which has the same value as the IGP metric until
  `admin-weight` is set. `admin-weight` moves only the TE paths; the IGP's routes stay where they are. `path weight` is
  the total of whichever metric chose the path, and `Accumulative metrics` shows the totals of both.

## 5. Where each part is configured

The configuration examples are on the earlier pages; this table only says which router, and where.

| Part | Router | IOS XR | IOS XE |
|---|---|---|---|
| Reservable bandwidth | All core routers | `rsvp` → `interface …` → `bandwidth <kbps>` | `ip rsvp bandwidth <kbps>` on the interface |
| TE on a link | All core routers | `mpls traffic-eng` → `interface …` | `mpls traffic-eng tunnels`, globally and on the interface |
| Carrying it in IS-IS | All core routers | `mpls traffic-eng level-2-only` and `mpls traffic-eng router-id …` under the address family | `mpls traffic-eng level-2` and `mpls traffic-eng router-id …` under `router isis` |
| Link color | The exit router of that direction | `mpls traffic-eng` → `interface …` → `attribute-flags <value>` | `mpls traffic-eng attribute-flags <value>` on the interface |
| TE metric | The exit router of that direction | `mpls traffic-eng` → `interface …` → `admin-weight <value>` | `mpls traffic-eng administrative-weight <value>` on the interface |
| Tunnel | Headend | `interface tunnel-te<n>` | `interface Tunnel<n>` and `tunnel mode mpls traffic-eng` |
| Path | Headend | `path-option <number> dynamic` or `path-option <number> explicit name <name>` | `tunnel mpls traffic-eng path-option …` |
| Requested bandwidth | Headend | `signalled-bandwidth <kbps>` | `tunnel mpls traffic-eng bandwidth <kbps>` |
| Affinity | Headend | `affinity <value> mask <mask>` | `tunnel mpls traffic-eng affinity <value> mask <mask>` |
| Choice of metric | Headend | `path-selection metric igp` | `tunnel mpls traffic-eng path-selection metric igp` |
| Priority | Headend | `priority <setup> <hold>` | `tunnel mpls traffic-eng priority <setup> <hold>` |
| autoroute | Headend | `autoroute announce` | `tunnel mpls traffic-eng autoroute announce` |
| Static route | Headend | `<prefix> tunnel-te<n>` under `router static` | `ip route <prefix> <mask> Tunnel<n>` |
| FA | Both ends | `forwarding-adjacency` | `tunnel mpls traffic-eng forwarding-adjacency` |
| Periodic reoptimization | Headend | `reoptimize <seconds>` under `mpls traffic-eng` | `mpls traffic-eng reoptimize timers frequency <seconds>` |
| Requesting FRR | Headend | `fast-reroute` (for node protection, `fast-reroute protect node`) | `tunnel mpls traffic-eng fast-reroute` (for node protection, `node-protect`) |
| Backup tunnel | PLR | `interface tunnel-te<n>` and an explicit path | `interface Tunnel<n>` and an explicit path |
| Attaching the backup | PLR | `mpls traffic-eng` → `interface <IF>` → `backup-path tunnel-te <n>` | `interface <IF>` → `mpls traffic-eng backup-path Tunnel<n>` |

On IOS XR, what concerns a link goes under `rsvp` and `mpls traffic-eng`, and what concerns a tunnel goes under
`interface tunnel-te<n>`. That is why the same interface name is written in two blocks.

:::note
The outputs and measurements are sourced on each page. Among the IOS XE rows on this page, the commands that a page's
sources list as not run on this board come from the documents and the CLI's `?`.
:::
