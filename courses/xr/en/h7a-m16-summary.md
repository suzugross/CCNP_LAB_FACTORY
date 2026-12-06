# M16 — Summary: the parts and how they fit

This unit was about getting by with too few IPv4 addresses. This page puts the parts back into one picture.

## 1. The picture

The circled numbers follow the order of the pages. A number next to a device's name is something that happens inside
that device.

:::topo
nodes:
  H1: {at: [0, 0], kind: host, label: "H1"}
  CPE1: {at: [1.6, 0], label: "CPE1 (①)"}
  CPE2: {at: [1.6, 1], label: "CPE2"}
  SW1: {at: [3.1, 0.5], label: "SW1"}
  CGN1: {at: [4.7, 0.5], label: "CGN1 (②)"}
  V6H: {at: [1.6, 2.5], kind: host, label: "V6H"}
  CE6: {at: [1.6, 3.5], kind: host, label: "CE6"}
  SW2: {at: [3.1, 3], label: "SW2"}
  XLAT1: {at: [4.7, 3], label: "XLAT1 (④ ⑤)"}
  PE1: {at: [7.2, 1.75], label: "PE1"}
  X1: {at: [9.8, 0.5], label: "X1 (AS 65010)"}
  X2: {at: [9.8, 3], label: "X2 (AS 65020)"}
  SRV: {at: [7.2, 3.9], kind: host, label: "SRV (③)"}
links:
  - {a: H1, b: CPE1}
  - {a: CPE1, b: SW1}
  - {a: CPE2, b: SW1}
  - {a: SW1, b: CGN1}
  - {a: CGN1, b: PE1, label: "② IPv4"}
  - {a: V6H, b: SW2}
  - {a: CE6, b: SW2}
  - {a: SW2, b: XLAT1, label: "④ ⑤ IPv6"}
  - {a: XLAT1, b: PE1, label: "④ ⑤ IPv4"}
  - {a: PE1, b: X1}
  - {a: PE1, b: X2}
  - {a: X1, b: X2}
  - {a: PE1, b: SRV, label: "③ DNS64"}
frames:
  - {label: "ACCESS A (IPv4)", nodes: [CPE1, CPE2, SW1]}
  - {label: "ACCESS B (IPv6 only)", nodes: [V6H, CE6, SW2]}
:::

- ① CPE1 puts its home behind its own address, 100.64.0.11, in the shared address space. This is the first NAT44.
- ② CGN1 puts the subscribers behind public addresses. This is the second one. H1 and CPE2 reach X1 as 198.51.100.1.
- ③ SRV, the DNS64, has only the A record of `www.lab.example`. It answers with 2001:db8:64::cb00:7101, the IPv4
  address behind the prefix.
- ④ XLAT1, the NAT64, recognizes the prefix, reads 203.0.113.1 out of the destination, and gives V6H the address
  198.51.100.17 with an entry in its table.
- ⑤ XLAT1, now as the border relay of MAP-T, gets an IPv4 packet for 198.51.100.33, port 2000. It computes
  2001:db8:100:1f:0:c633:6421:f from the address and the port, and keeps no entry.

## 2. Two questions

**Who remembers what?** NAT444 keeps an entry on CGN1 for each inside address and port in use, and another on CPE1 for
its own home. NAT64 keeps its entries on XLAT1, and DS-Lite keeps them on the AFTR. In MAP the center keeps none: the
address and port say which customer, and the NAT44 sits in each customer edge, for one household. The state did not
vanish; it found a smaller room.

**What does the far side see, and can anybody trace it?** The two telnets on [the CGN page](h0-m16-cgn.html#s4-1)
reach X1 as 198.51.100.1, and differ only in the port. Tracing a complaint back to a subscriber therefore takes the
port and the time, and a record: entries expire, so CGN1's table says nothing about last month. In MAP, the rule and
the record of prefixes tell whose port it was, with no log of flows.

## 3. How the parts connect

Each row says what a part takes in and what it gives out. The links go to the section that explains the part.

| Part | Where | Takes | Produces |
|---|---|---|---|
| [First NAT44](h0-m16-cgn.html#s2-1) | CPE1 | The addresses and ports of a home | One address in the shared address space |
| [Second NAT44, CGN](h0-m16-cgn.html#s2-2) | CGN1 | Shared address space | A public address and port, and an entry that keeps no destination |
| [PAP and BPA](h0-m16-cgn.html#s2-3) | CGN1 | The pool | Which address a subscriber gets, and in which port blocks the ports come |
| [Advertising the pool](h0-m16-cgn.html#s3-3) | CGN1, XLAT1 | A pool that no interface has | A route to the pool in PE1's table, so the answers come back |
| [DNS64](h2-m16-nat64.html#s2-4) | SRV | An A record, when there is no AAAA | An AAAA record with the prefix |
| [NAT64](h2-m16-nat64.html#s2-1) | XLAT1 | An IPv6 packet to the prefix | An IPv4 packet from the pool, and an entry in the BIB and the session table |
| [MAP rules](h4-m16-map-t.html#s2-2) | XLAT1 and every customer edge | An IPv4 prefix, an IPv6 prefix and a share ratio | EA bits, a PSID and a port set |
| [MAP-T, border relay](h4-m16-map-t.html#s2-1) | XLAT1 | The destination address and port of an IPv4 packet | The IPv6 address of the customer edge |
| [MAP-E](h4-m16-map-t.html#s2-3) | Border relay and customer edge | The same rules | The IPv4 packet inside an IPv6 packet |
| [DS-Lite](h4-m16-map-t.html#s2-4) | B4 and AFTR | IPv4 in an IPv6 tunnel | One NAT44, on the AFTR, whose table also holds the tunnel's IPv6 address |

## 4. Easy to mix up

- **NAT44, NAT444, CGN.** NAT44 is one translation between IPv4 addresses. NAT444 is two of them in a row, with the
  shared address space in between. CGN is the provider's one. A route for the shared address space must not be passed
  to another provider; only the pool is advertised.
- **EIM and EIF.** EIM is about the way out: one inside address and port keep the same outside pair, whichever
  destination is contacted. EIF is about the way in: any outside address may use a mapping that exists.
- **DNS64 and NAT64.** They share the prefix and nothing else. A host that already has the address needs no DNS64, and
  DNS64 makes no entry in the NAT64. Two prefixes that differ give an address that XLAT1 treats as ordinary IPv6.
- **The well-known prefix and the network-specific one.** 64:ff9b::/96 must not represent IPv4 addresses that are not
  global. The server of this board has a documentation address, so the board uses 2001:db8:64::/96.
- **"Translated IPv4" in `show nat64 translations`.** The heading names the address that was translated, not the one
  printed under it: the value under it is an IPv6 address.
- **Share ratio, PSID, EA bits.** With share ratio 16, the PSID is 4 bits, and the display calls it
  `Share-ratio-bits`. The EA bits are the 4 bits of the IPv4 suffix and the 4 bits of the PSID, 8 in all; they are
  nowhere in the display.
- **MAP-T, MAP-E and DS-Lite.** MAP-T translates, MAP-E encapsulates, and both put the NAT in the customer edge.
  DS-Lite also encapsulates, but the NAT is at the AFTR, with a table.

## 5. Where each part is configured

The configuration examples are on the earlier pages. This table only says which device, and where.

| Part | Device | Where |
|---|---|---|
| First NAT44 | CPE1 | `ip nat inside source list … interface … overload`; `ip nat inside` and `ip nat outside` on the interfaces |
| CGN modes | CGN1 | Global `ip nat settings mode cgn` and `ip nat settings pap`, before anything else |
| Pool and rule | CGN1 | Global `ip nat pool …`, `ip access-list standard …`, `ip nat inside source list … pool … overload` |
| Inside and outside | CGN1 | `ip nat inside` on the subscriber side, `ip nat outside` on the core side |
| NAT64 prefix | XLAT1 | Global `nat64 prefix stateful <prefix>/96`, the same as DNS64's |
| NAT64 pool and rule | XLAT1 | Global `nat64 v4 pool …` and `nat64 v6v4 list … pool … overload`, with an `ipv6 access-list` |
| NAT64 and MAP-T on an interface | XLAT1 | `nat64 enable` on both sides |
| DNS64 | SRV | `dns64 <prefix> { … };` in the `options` of BIND |
| MAP-T domain | XLAT1 | `nat64 map-t domain <n>` → `default-mapping-rule`, `basic-mapping-rule` → `ipv6-prefix`, `ipv4-prefix`, `port-parameters share-ratio` |
| Advertising a pool | CGN1, XLAT1 | `ip route <pool> <mask> Null0` and `network … mask …` under `router bgp` → `address-family ipv4`. For MAP-T a covering prefix, shorter than the rule's |
| Sending the translated packets on | XLAT1 | `ipv6 route <domain prefix> <customer side>` |

On IOS XE, the NATs of this board are global lines plus a line on each interface.

:::note
The outputs and measurements are sourced on each page. What was tried and what was only read is listed in the
[Appendix](h8-m16-appendix.html).
:::
