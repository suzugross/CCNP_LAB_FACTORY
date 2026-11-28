# M15 — Traffic engineering (RSVP-TE)

This unit steers traffic onto paths other than the IGP's shortest path. The ingress router decides the path, and RSVP
reserves bandwidth along it and hands out the labels. The method is called RSVP-TE.

The lab is XRT-18. The provider core has six routers. PE1 and PE2 are the edges, with the customers CE1 and CE2 behind
them. The numbers on the links are the IS-IS metrics.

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
  - {label: "IS-IS CORE", nodes: [PE1, P1, P2, P3, P4, PE2]}
:::

From PE1 to PE2 there is a top path through P1 and P2 (cost 30) and a bottom path through P3 and P4 (cost 60). This
board has four problems.

- **There are two paths, and only one is used.** The IGP keeps only the shortest, the top path. With flows of 10 Mbps and
  95 Mbps, and a limit of 100 Mbps per link, it still sends both along the top. The bottom path stays empty. The IGP
  knows the metrics and has no idea how busy a link is.
  → [The TE foundation: IGP extensions and CSPF](g0-m15-igp-cspf.html), Task [M15-1](g1-m15-practice.html)
- **A path can be computed, and packets still will not take it.** Each router looks only at the destination and picks
  its own next hop. If PE1 hands a packet to P3 on the bottom path, P3 sends it to P1, along its own shortest path. The
  trip along the bottom path lasts one hop.
  → [Building a tunnel: RSVP and steering traffic](g2-m15-rsvp-tunnel.html), Task [M15-2](g3-m15-practice-2.html)
- **Bandwidth is not the only request.** Stay off this link; let the important tunnel through first; move to a better
  path when the network changes. Moving a metric changes the path of every destination through that link, on every
  router. The request was about one tunnel, and everything moves.
  → [Choosing the path: constraints, priority and reoptimization](g4-m15-constraints.html), Tasks [M15-3 and M15-4](g5-m15-practice-3.html)
- **When the middle of a path breaks, only the ingress can fix it.** A router along the way holds one line that swaps a
  label. If the link after it fails, packets have nowhere to go until PE1, at the ingress, has finished building a new
  path.
  → [Fast Reroute](g6-m15-frr.html), Task [M15-5](g7-m15-practice-4.html)

The next pages deal with them one at a time, each followed by lab tasks. The [Summary](g7a-m15-summary.html), which puts
the parts side by side, and the [Appendix](g8-m15-appendix.html), with the details left out of the main pages, come at
the end.

:::note
This unit covers 3.2 of the CCNP Service Provider blueprint (SPCOR). The lab runs IOS XRv 9000 26.1.1 on PE1; IOS XRd
26.1.1 on P1, P2 and PE2; and IOS XE 17.15 (IOL) on P3, P4, CE1 and CE2. The 10 Mbps and 95 Mbps figures are examples for
the reading pages and are not the task values. That P3 sends to P1 can be seen in the route output in section 2.7 of
"Building a tunnel".
:::
