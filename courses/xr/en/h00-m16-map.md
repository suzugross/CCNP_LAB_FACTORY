# M16 — IPv6 transition and BGP origin validation

This unit is about two kinds of shortage. IPv4 addresses ran out, and the networks that live on them have to share, or
to move to IPv6 in steps. And nothing in BGP says who may advertise a route, so the owner of an address and the network
that attracts its traffic can be two different networks.

The lab is XRT-19. A provider (AS 65000) has two access segments: A on top, with IPv4 subscribers, and B at the bottom,
with IPv6 only. PE1 is the border to the upstreams X1 and X2, and to the server SRV.

:::topo
nodes:
  H1: {at: [0, 0], kind: host, label: "H1"}
  CPE1: {at: [1.5, 0], label: "CPE1"}
  CPE2: {at: [1.5, 0.9], label: "CPE2"}
  SW1: {at: [3, 0.45], label: "SW1"}
  CGN1: {at: [4.5, 0.45], label: "CGN1"}
  V6H: {at: [1.5, 2.2], kind: host, label: "V6H"}
  CE6: {at: [1.5, 3.1], kind: host, label: "CE6"}
  SW2: {at: [3, 2.65], label: "SW2"}
  XLAT1: {at: [4.5, 2.65], label: "XLAT1"}
  PE1: {at: [6, 1.55], label: "PE1"}
  X1: {at: [7.9, 0.45], label: "X1"}
  X2: {at: [7.9, 2.65], label: "X2"}
  SRV: {at: [6, 2.9], kind: host, label: "SRV"}
links:
  - {a: H1, b: CPE1}
  - {a: CPE1, b: SW1}
  - {a: CPE2, b: SW1}
  - {a: SW1, b: CGN1}
  - {a: CGN1, b: PE1}
  - {a: V6H, b: SW2}
  - {a: CE6, b: SW2}
  - {a: SW2, b: XLAT1}
  - {a: XLAT1, b: PE1}
  - {a: PE1, b: X1}
  - {a: PE1, b: X2}
  - {a: X1, b: X2}
  - {a: PE1, b: SRV}
frames:
  - {label: "ACCESS A (IPv4)", nodes: [CPE1, CPE2, SW1]}
  - {label: "ACCESS B (IPv6 only)", nodes: [V6H, CE6, SW2]}
:::

This board has three problems.

- **There are not enough public addresses.** For segment A the provider has 198.51.100.1 to 198.51.100.14. That is
  fourteen addresses, and the fifteenth home is out. Hiding a home behind CPE1 does not help: each home still takes
  one address.
  → [Running out of addresses: NAT444 and CGN](h0-m16-cgn.html), Task [M16-1](h1-m16-practice.html)
- **Some subscribers have no IPv4 at all.** V6H has only IPv6, and the server it wants has only IPv4. No link is down;
  the two simply have no address family in common. Subscribers on such a segment can also share IPv4 addresses without
  the provider keeping a table of their flows.
  → [From an IPv6-only side to IPv4: NAT64 and DNS64](h2-m16-nat64.html), Task [M16-2](h3-m16-practice-2.html), and
  [Sharing addresses: MAP-T, MAP-E and DS-Lite](h4-m16-map-t.html), Task [M16-3](h5-m16-practice-3.html)
- **The wrong network attracts the traffic.** X1 has 203.0.113.0/24. X2 advertises 203.0.113.128/25, half of it, and
  PE1 chooses the longer prefix. Traffic for 203.0.113.129 leaves by the wrong door. BGP asked nobody whether X2 may
  advertise it.
  → [Who may originate this route: RPKI, origin validation and BGPsec](h6-m16-rpki.html), Tasks
  [M16-4 to M16-6](h7-m16-practice-4.html)

The next pages deal with them one at a time, each followed by lab tasks. The [Summary](h7a-m16-summary.html), which puts
the parts side by side, and the [Appendix](h8-m16-appendix.html), with the details left out of the main pages, come at
the end.

:::note
This unit covers 2.7 (IPv6 transition) and 1.5.e (BGPsec) of the CCNP Service Provider blueprint (SPCOR). The lab runs
IOS XRd 26.1.1 on PE1, Catalyst 8000V 17.15 on CGN1 and XLAT1, IOS XE 17.15 (IOL) on X1, X2, CPE1, CPE2, H1, V6H and CE6,
and Ubuntu 24.04 on SRV. CE6 stands in for a MAP customer edge: it only counts packets.
:::
