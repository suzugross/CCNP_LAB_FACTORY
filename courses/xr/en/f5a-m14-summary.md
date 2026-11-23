# M14 — Summary: the parts and how they fit

Multicast brings in many words at once: IGMP, PIM, RP, shared tree, Register, (\*,G), (S,G), DR, querier. On this
board they all describe one thing: how one channel from SRC1 reaches RCV2 and RCV3. This page follows that channel
across the board again, answers three questions about it, and only then lines up the words.

## 1. The picture

The figure follows one channel, 239.1.1.1, from SRC1 to RCV2 and RCV3. The RP is P1's Loopback0 (10.255.0.11),
configured by hand on every router. The circled numbers on the links give the order in which things happen.

:::topo
nodes:
  SRC1: {at: [0, 0], kind: host, label: "SRC1 (source)"}
  PE1: {at: [1.7, 0], label: "PE1 (first hop)"}
  P1: {at: [3.4, 1.35], label: "P1 (RP)"}
  PE2: {at: [5.1, 0], label: "PE2 (last hop)"}
  RCV2: {at: [6.8, 0], kind: host, label: "RCV2 (receiver)"}
  PE4: {at: [5.1, 1.7], label: "PE4 (last hop, DR)"}
  PE3: {at: [3.4, 2.9], label: "PE3 (querier)"}
  SW1: {at: [5.1, 2.9], label: "SW1"}
  RCV3: {at: [6.8, 2.9], kind: host, label: "RCV3 (receiver)"}
links:
  - [SRC1, PE1, "③ data"]
  - [PE1, P1, "③ Register"]
  - [PE1, PE2, "⑤ (S,G) Join, data"]
  - {a: P1, b: PE2, label: "② Join  ④ data\n⑤ Prune", t: 0.42}
  - [P1, PE3, ""]
  - [PE2, PE4, "② ⑤ Join\n④ ⑤ data"]
  - [PE2, RCV2, "① report\n④ ⑤ data"]
  - [PE3, SW1, ""]
  - [PE4, SW1, "④ ⑤ data"]
  - [SW1, RCV3, "① report\n④ ⑤ data"]
:::

- ① RCV2 and RCV3 report with IGMP that they want 239.1.1.1. On ACCESS-3, PE3 and PE4 both hear RCV3's report. PE3 is
  the querier (the lower address, .252) and PE4 is the DR (the higher address, .253). The DR is the one that acts.
- ② The last-hop routers, PE2 and PE4, send a (\*,G) Join toward the RP, one hop at a time: PE4 to PE2, PE2 to P1.
  Each router on the way remembers the interface the Join came in on. Those interfaces make up the shared tree, with
  its root at P1.
- ③ SRC1 starts sending. PE1, the first-hop router, knows nothing about the receivers. It wraps each packet in a
  Register message and sends it to the RP by unicast.
- ④ P1 takes the packet out of the Register and sends it down the shared tree: P1 to PE2, PE2 to RCV2 and to PE4, PE4
  onto ACCESS-3.
- ⑤ The packets have told PE2 and PE4 the source's address. PE2's shortest path to SRC1 is the direct link to PE1, not
  the way through P1. PE2 sends an (S,G) Join to PE1, PE4 sends one to PE2, and PE2 tells P1 that it no longer needs
  SRC1's packets on the shared tree (a Prune). From then on the channel runs PE1 → PE2 → RCV2 and PE2 → PE4 → RCV3,
  and P1 is no longer on its path.

## 2. Three questions

Each step answers one of three questions.

**Who says there is a receiver?** The receiver itself, with IGMP. A host that wants a group sends an IGMP report onto
its LAN, and the router keeps a table of the groups that have members on each interface (`show igmp groups`). To keep
the table current, one router per LAN, the querier, asks at intervals who is still a member; the query interval is 60
seconds on both IOS XR and IOS XE here.

When two routers share a LAN, they split the jobs by address: the lowest address is the querier, and the highest (with
the default DR priority) is the DR, which alone joins upstream for the LAN. On ACCESS-3 those are two different
routers. One asks, the other acts.

**How does the first packet find receivers that PE1 knows nothing about?** Through the RP. Every router knows the RP's
address for the group, so the receivers' side and the source's side have a place to meet without knowing each other.
The receivers' routers join toward the RP: the shared tree, (\*,G), "this group, from any source". The source's router
sends the first packets to the RP inside Registers.

While the RP sends a source's packets down the shared tree, it also joins toward the source, so that the packets reach
it natively, and then tells the first-hop router to stop registering (Register-Stop). PE1 needs to know where the RP
is, not where the receivers are.

**Why does the tree change after the first packets?** Because the shared tree goes through the RP, and the RP is not
always on the shortest path. PE2 reaches the RP over CORE-2 but reaches SRC1 directly over CORE-12. Until the first
packet arrives, PE2 does not know the source's address and can only join toward the RP.

Once it knows, it joins the shortest-path tree, (S,G), "this group, from this source", and prunes that source off the
shared tree. Both IOS XR and IOS XE switch after the first packet by default; `spt-threshold infinity` keeps a router
on the shared tree.

In PIM-SM, a router accepts a group's packets on one interface only: the one its unicast route points out of toward
the source (for an (S,G) entry) or toward the RP (for a (\*,G) entry). This is the RPF check. After the switch, PE2
keeps both entries, and they accept packets on different interfaces.

The (\*,G) entry accepts on the link to P1, and the (S,G) entry on the link to PE1 (the output is in
[section 3.5 of the page on IGMP and PIM sparse mode](f0-m14-igmp-pim-sm.html#s3-5)).

On P1, the entry `(192.168.1.1,239.1.1.1)RPT` shows the interface toward PE2 as `off Prune`. P1 was the place to meet,
not the way to travel.

## 3. Two other trees, and how routers learn the RP

- **SSM.** The receiver names the source as well as the group (with IGMPv3, or MLDv2 in IPv6), and the last-hop router
  joins straight toward the source with an (S,G) Join. There is no RP, no shared tree, no Register and no switch. IOS XR
  treats 232.0.0.0/8 as SSM by default; IOS XE does so only after `ip pim ssm default` or with a configured range. In
  an SSM range, a report that does not name a source (IGMPv1 or v2) is dropped.
- **BIDIR.** Only the shared tree, used in both directions. There is no (S,G) state and no Register, and on each link
  one router, the DF, forwards toward the RP and onto the link. It suits groups in which every member sends, such as a
  conference.
- **The RP's address.** In PIM-SM and BIDIR every router must map each group to the same RP. There are three ways to
  tell them: static; BSR (the standard: candidate RPs announce themselves to the BSR, the BSR floods the list hop by hop
  on 224.0.0.13, and each router picks the RP with the lowest priority value); and Auto-RP (Cisco's own: candidate RPs
  announce themselves on 224.0.1.39, and a mapping agent picks the highest address for each range and announces it on
  224.0.1.40). When a static RP and a learned one cover the same groups, the learned one wins unless the static one is
  configured with `override`.

## 4. The words and the parts

A magazine sold through newsagents works much the same way, and the right-hand column uses it as a picture: SRC1 is
the publisher, the set-top boxes are subscribers, and the routers are the newsagents and the depots in between.

| Word | What it is | For a magazine |
|---|---|---|
| Group address (G) | The destination of a multicast stream: 224.0.0.0/4 in IPv4, FF00::/8 in IPv6 | The title of the magazine |
| Source (S) | The host that sends to the group; SRC1 | The publisher |
| Receiver | A host that has joined the group; RCV2, RCV3 | A subscriber |
| IGMP, MLD | Between hosts and their router: which groups have members on this LAN | Telling the local newsagent which titles you want |
| Querier | The one router per LAN that asks, at intervals, who is still a member | The newsagent who asks every month who still wants it |
| PIM | Between routers: builds the tree from the members back toward the source or the RP | The newsagents' orders, passed up the chain |
| DR | The router on a LAN that joins upstream for its receivers and registers its sources | The one newsagent on the street who places the orders |
| RP | The router where the receivers' Joins and a source's first packets meet | The central depot |
| Register | The first-hop router's unicast message that carries a source's packet to the RP | The first copies, sent to the depot by courier |
| (\*,G), shared tree | State for "this group, from any source"; the tree with its root at the RP | Delivery from the depot, whoever published the issue |
| (S,G), shortest-path tree | State for "this group, from this source"; the tree with its root at the source, also called the source tree | Delivery straight from the publisher's warehouse |
| RPF check | A packet is accepted only on the interface that points back toward its source (or the RP) | Taking a delivery only from the van that comes from the depot's side |
| DF (BIDIR) | On each link, the one router that forwards toward the RP and onto the link | The one shop on each street that passes copies on |
| BSR, Auto-RP | Two ways for every router to learn the RP's address | The notice that tells every shop where the depot is |

## 5. Parts that are easy to mix up

- **The DR, the querier and the DF.** They are three separate elections on the same kind of LAN, and they need not
  pick the same router. The querier (IGMP) is the lowest address, and it only asks. The DR (PIM) has the highest DR
  priority, then the highest address, and it joins and registers. The DF (BIDIR only) is the router with the best
  route to the RP, chosen for each RP on each link. On ACCESS-3, PE3 is the querier and PE4 the DR. For a BIDIR RP on
  P1, PE3 is the DF: it has a direct link to P1, while PE4's path to P1 goes through PE2.
- **(\*,G) and (S,G).** (\*,G) means "this group, from any source", and its RPF interface points toward the RP. (S,G)
  means "this group, from this source", and its RPF interface points toward the source. PIM-SM uses both, SSM only
  (S,G), and BIDIR only (\*,G).
- **IGMP and PIM.** IGMP runs between hosts and the routers on their LAN; PIM runs between routers. A router speaks
  IGMP toward its hosts and PIM toward other routers. IOS XR starts both on an interface with one command.
- **The RP and the source.** The RP is a router address that every router agrees on, not the sender of the channel.
  With the default switch it carries a channel only for the first packets, and in SSM there is no RP at all.

## 6. Key points

- The receivers ask, and the routers build the tree from them back toward the sender. IGMP (MLD in IPv6) runs between
  hosts and their router, PIM between routers.
- In PIM-SM, the receivers' routers join toward the RP ((\*,G), the shared tree), and the source's router sends the
  first packets to the RP inside Registers. The RP is where the two meet.
- After the first packets, the last-hop routers join the source directly ((S,G), the shortest-path tree) and prune it
  off the shared tree: by default on both IOS XR and IOS XE.
- A router accepts a group's packets only on the interface toward the source or the RP (the RPF check).
- On a LAN with two routers, the lowest address is the IGMP querier and the highest is the PIM DR. The DR joins.
- SSM: the receiver names the source, and there is no RP. BIDIR: one shared tree used in both directions, a DF on each
  link, no (S,G).
- Every router learns the RP's address from its configuration (static), from BSR or from Auto-RP.

## 7. Where each part is configured

### 7.1 Where each part lives on IOS XR and IOS XE

On IOS XR, multicast is configured in three blocks, and the first one decides where the other two apply. On IOS XE the
same parts are global commands and interface commands. The configuration examples are on the earlier pages; this
table only says where to look.

| Part | IOS XR | IOS XE |
|---|---|---|
| Multicast routing on the interfaces (starts PIM and IGMP) | `multicast-routing` → `address-family ipv4` → `interface all enable`, or one interface | `ip multicast-routing`, and `ip pim sparse-mode` on each interface |
| The RP, and what happens to which groups: static RP, SSM range, BIDIR, the switch to the shortest-path tree, BSR, Auto-RP | `router pim` → `address-family ipv4` | Global commands: `ip pim rp-address`, `ip pim ssm default` or `range`, `ip pim bidir-enable`, `ip pim spt-threshold`, `ip pim bsr-candidate`, `ip pim rp-candidate`, `ip pim send-rp-announce`, `ip pim send-rp-discovery` |
| PIM on one interface: DR priority, turning PIM off | `router pim` → `address-family ipv4` → `interface <if>` | `ip pim dr-priority` on the interface |
| IGMP on one interface: the version, the router as a member, a static group | `router igmp` → `interface <if>` | `ip igmp version`, `ip igmp join-group`, `ip igmp static-group` on the interface |
| IPv6 | The same blocks with `address-family ipv6`; MLD under `router mld` | `ipv6 multicast-routing`, `ipv6 pim rp-address`; `ipv6 mld …` on the interface |
| The group lists these commands refer to | `ipv4 access-list <name>`, with lines such as `permit ipv4 239.2.0.0 0.0.255.255 any` | `access-list <number> permit 239.2.0.0 0.0.255.255` |

On IOS XR, `interface all enable` under `multicast-routing` starts PIM and IGMP version 3 on every interface,
Loopback0 included, and `router pim` and `router igmp` need no `interface` lines unless an interface should behave
differently.

The reverse does not hold: `router pim` with an RP and nothing else enables no interface, and `show pim interface`
answers `No interfaces found for VRF default.` and nothing else.

### 7.2 The pages and the tasks of XRT-16

The six tasks are in lab XRT-16, two after each of the three body pages. You configure PE1, PE2, P1, PE3 and PE4. The
hosts SRC1, RCV2 and RCV3 only join groups and send, to test your work. The configuration examples on the pages use
other values than the tasks.

| Page | Tasks | What the tasks ask for |
|---|---|---|
| Delivering one stream to many: IGMP and PIM sparse mode | M14-1, M14-2 | PIM-SM with a static RP for part of the group range; keeping some groups on the shared tree |
| Two other trees: SSM and bidirectional PIM | M14-3, M14-4 | SSM ranges and IGMPv3; bidirectional PIM with another RP |
| Finding the RP, IPv6, and troubleshooting | M14-5, M14-6 | BSR with candidates in a set order; an IPv6 trial that has never delivered anything |

:::note
The values on this page, and the `show mrib route` output mentioned in section 2, were taken on the XRT-16 board, with IOS XRd 26.1.1 (PE1, PE2, P1, PE3) and IOS XE 17.15 on IOL
(PE4 and the hosts), using the values of the examples on these pages (group 239.1.1.1, RP 10.255.0.11 for all
groups). The querier and the DR on ACCESS-3, the shared tree and the switch, the Prune on P1, the query interval, the
SSM default and the DF on ACCESS-3 were measured there. That IOS XRd forwards multicast was measured on a PoC board
with IOS XRv 9000 26.1.1 and IOS XRd 26.1.1 side by side, and again on XRT-16; the IOS XRd data sheet and the release
notes for 26.1.1 say nothing about multicast. Sources: RFC 7761 (PIM-SM; section 4.3.2 for the DR), RFC 2236
(IGMPv2), RFC 3376 (IGMPv3), RFC 4604 (section 3.5) and RFC 4607 (SSM), RFC 5015 (BIDIR), RFC 5059 (BSR); the
Multicast Configuration Guide (IOS XR 26.1.x–26.3.x) and Multicast Command Reference for the Cisco 8000, and the Multicast Configuration
Guide (IOS XR 25.x) and Command Reference for the ASR 9000; the IP Multicast Configuration Guide (IOS XE 17.x) and
the Cisco IOS IP Multicast Command Reference. All checked in November 2026.
:::
