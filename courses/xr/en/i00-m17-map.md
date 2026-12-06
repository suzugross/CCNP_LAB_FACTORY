# M17 — BGP origin validation

Nothing in BGP says who may advertise a route, so the owner of an address and the network that attracts its traffic can
be two different networks. This unit is about the machinery that answers the question from the side of the address
holder.

The lab is XRT-21. It takes the core, the upstreams and the server out of the M16 board. PE1 of the provider (AS 65000)
is the border to the upstreams X1 and X2, and to SRV, which runs the RPKI cache. CGN1 and XLAT1 are routers of the same
provider, connected to PE1 by iBGP.

:::topo
nodes:
  CGN1: {at: [0, 0], label: "CGN1"}
  XLAT1: {at: [0, 1.8], label: "XLAT1"}
  PE1: {at: [2, 0.9], label: "PE1"}
  SRV: {at: [2, 2.7], kind: host, label: "SRV (RPKI cache)"}
  X1: {at: [5, 0], label: "X1 (AS 65010)"}
  X2: {at: [5, 1.8], label: "X2 (AS 65020)"}
  T: {at: [7.2, 0], kind: host, label: "server 203.0.113.129"}
links:
  - {a: CGN1, b: PE1, label: "iBGP"}
  - {a: XLAT1, b: PE1, label: "iBGP"}
  - {a: PE1, b: X1, label: "203.0.113.0/24"}
  - {a: PE1, b: X2, label: "203.0.113.128/25"}
  - {a: X1, b: X2}
  - {a: PE1, b: SRV}
  - {a: X1, b: T}
frames:
  - {label: "AS 65000", nodes: [CGN1, XLAT1, PE1]}
:::

This board has three problems.

- **The wrong network attracts the traffic.** X1 has 203.0.113.0/24. X2 advertises 203.0.113.128/25, half of it, and
  PE1 chooses the longer prefix. Traffic for 203.0.113.129 leaves by the wrong door. BGP asked nobody whether X2 may
  advertise it.
  → [Who may originate this route: RPKI, origin validation and BGPsec](i0-m17-rpki.html), Task [M17-1](i1-m17-practice.html)
- **PE1 checks, and the other routers do not hear of it.** CGN1 and XLAT1 have no session with the cache. Once PE1
  leaves the invalid routes out, they cannot tell a valid route from one that was never checked.
  → [3.2 Dropping on receipt](i0-m17-rpki.html#s3-2), [3.3 Carrying the result over iBGP](i0-m17-rpki.html#s3-3),
  Task [M17-2](i1-m17-practice.html)
- **Checking IPv4 does not check IPv6.** The cache is shared: one RTR session carries the IPv4 and IPv6 VRPs. The two
  lines that act on them are not: each address family has its own.
  → [3.4 IPv6 and the router's own authorizations](i0-m17-rpki.html#s3-4), Task [M17-3](i1-m17-practice.html)

The next page deals with them in turn, followed by the lab tasks. The [Summary](i1a-m17-summary.html), which puts the
parts side by side, and the [Appendix](i2-m17-appendix.html), with the details left out of the main page, come at the
end.

:::note
This unit covers 1.5.e (BGPsec) of the CCNP Service Provider blueprint (SPCOR), with the RPKI underneath it. The lab runs
IOS XRd 26.1.1 on PE1, Catalyst 8000V 17.15 on CGN1 and XLAT1, IOS XE 17.15 (IOL) on X1 and X2, and Ubuntu 24.04 on SRV.
The devices are configured as the same devices in XRT-19, the lab of unit M16.
:::
