# M14 — Multicast

This unit is about sending one stream to many receivers at once: multicast.

The lab is XRT-16. A provider carries TV channels from a head-end, SRC1, to set-top boxes, RCV2 and RCV3.

:::topo
nodes:
  SRC1: {at: [0, 0], kind: host, label: "SRC1 (head-end)"}
  PE1: {at: [1.7, 0], label: "PE1"}
  P1: {at: [3.4, 1.35], label: "P1"}
  PE2: {at: [5.1, 0], label: "PE2"}
  RCV2: {at: [6.8, 0], kind: host, label: "RCV2"}
  PE4: {at: [5.1, 1.7], label: "PE4"}
  PE3: {at: [3.4, 2.9], label: "PE3"}
  SW1: {at: [5.1, 2.9], label: "SW1"}
  RCV3: {at: [6.8, 2.9], kind: host, label: "RCV3"}
links:
  - {a: SRC1, b: PE1}
  - {a: PE1, b: PE2}
  - {a: PE1, b: P1}
  - {a: P1, b: PE2}
  - {a: P1, b: PE3}
  - {a: PE2, b: PE4}
  - {a: PE2, b: RCV2}
  - {a: PE3, b: SW1}
  - {a: PE4, b: SW1}
  - {a: SW1, b: RCV3}
:::

This board has three problems.

- **The same channel travels once for every viewer.** With unicast, SRC1 sends a separate copy to each receiver. A
  thousand set-top boxes, a thousand identical copies on SRC1's link.
  → [Delivering one stream to many](f0-m14-igmp-pim-sm.html)
- **One tree does not suit every stream.** Even a channel whose source is known from the start goes through a meeting
  point, the RP, to find that source. In a conference where everyone sends, the state on the routers grows with the
  number of senders.
  → [Two other trees](f2-m14-ssm-bidir.html)
- **The RP's address is typed into every router by hand.** Moving the RP means changing every router, and when the RP
  stops, the configuration still points at it. IPv6, and how to look for a fault when nothing arrives, are still to come.
  → [Finding the RP, IPv6, and troubleshooting](f4-m14-rp-ipv6-ts.html)

The next pages deal with them one at a time, each followed by lab tasks. A page that puts the parts side by side comes
just before the appendix.

:::note
This unit is section 4.4 of the CCNP Service Provider blueprint (SPCOR): 4.4.a, PIM (PIM-SM, PIM-SSM, PIM-BIDIR and
PIMv6), and 4.4.b, IGMP v1, v2 and v3 and MLD. It was the only section that M0 to M13 did not touch at all on the way
through the blueprint, and M14 starts the second round with it.

The lab runs IOS XRd 26.1.1 on PE1, PE2, P1 and PE3, and IOS XE 17.15 (IOL) on PE4 and the three hosts. The documents
for IOS XRd (its data sheet and the release notes for 26.1.1) say nothing about multicast; what was checked on this
virtual platform is listed in the appendix.
:::
