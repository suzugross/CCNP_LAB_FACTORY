# M16 — Summary: the parts and how they fit

This unit told two stories on one board: how to get by with too few addresses, and how to find out who may announce a
route. They use the same devices and otherwise have little to say to each other. This page puts the parts of both back
into one picture.

## 1. The picture

The circled numbers follow the order of the pages. ① to ⑤ are the first story; ⑥ to ⑨ are the second, in the order of
events. A number next to a device's name is something that happens inside that device.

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
  PE1: {at: [7.2, 1.75], label: "PE1 (⑦ ⑧)"}
  X1: {at: [9.8, 0.5], label: "X1 (AS 65010)"}
  X2: {at: [9.8, 3], label: "X2 (AS 65020)"}
  SRV: {at: [7.2, 3.9], kind: host, label: "SRV (③ ⑥)"}
links:
  - {a: H1, b: CPE1}
  - {a: CPE1, b: SW1}
  - {a: CPE2, b: SW1}
  - {a: SW1, b: CGN1}
  - {a: CGN1, b: PE1, label: "② IPv4\n⑨ iBGP: state"}
  - {a: V6H, b: SW2}
  - {a: CE6, b: SW2}
  - {a: SW2, b: XLAT1, label: "④ ⑤ IPv6"}
  - {a: XLAT1, b: PE1, label: "④ ⑤ IPv4\n⑨ iBGP: state"}
  - {a: PE1, b: X1, label: "203.0.113.0/24\n⑧ chosen"}
  - {a: PE1, b: X2, label: "⑦ 203.0.113.128/25\ninvalid"}
  - {a: X1, b: X2}
  - {a: PE1, b: SRV, label: "③ DNS64\n⑥ VRPs"}
frames:
  - {label: "ACCESS A (IPv4)", nodes: [CPE1, CPE2, SW1]}
  - {label: "ACCESS B (IPv6 only)", nodes: [V6H, CE6, SW2]}
:::

Too few addresses:

- ① CPE1 puts its home behind its own address, 100.64.0.11, in the shared address space. This is the first NAT44.
- ② CGN1 puts the subscribers behind public addresses. This is the second one. H1 and CPE2 reach X1 as 198.51.100.1.
- ③ SRV, the DNS64, has only the A record of `www.lab.example`. It answers with 2001:db8:64::cb00:7101, the IPv4
  address behind the prefix.
- ④ XLAT1, the NAT64, recognizes the prefix, reads 203.0.113.1 out of the destination, and gives V6H the address
  198.51.100.17 with an entry in its table.
- ⑤ XLAT1, now as the border relay of MAP-T, gets an IPv4 packet for 198.51.100.33, port 2000. It computes
  2001:db8:100:1f:0:c633:6421:f from the address and the port, and keeps no entry.

Who may announce a route:

- ⑥ SRV, the RPKI cache, hands PE1 four VRPs over RTR.
- ⑦ PE1 compares X2's 203.0.113.128/25 with them. A VRP covers it, none matches it: the state is invalid.
- ⑧ With `use validity`, the /25 has no best path. Packets for 203.0.113.129 follow 203.0.113.0/24, to X1.
- ⑨ PE1 tells CGN1 and XLAT1 the result in iBGP. Neither of them has a session with the cache.

## 2. Four questions

**Who remembers what?** NAT444 keeps an entry on CGN1 for each inside address and port in use, and another on CPE1 for
its own home. NAT64 keeps its entries on XLAT1, and DS-Lite keeps them on the AFTR. In MAP the center keeps none: the
address and port say which customer, and the NAT44 sits in each customer edge, for one household. The state did not
vanish; it found a smaller room.

**What does the far side see, and can anybody trace it?** The two telnets on [the CGN page](h0-m16-cgn.html#s4-1)
reach X1 as 198.51.100.1, and differ only in the port. Tracing a complaint back to a subscriber therefore takes the
port and the time, and a record: entries expire, so CGN1's table says nothing about last month. In MAP, the rule and
the record of prefixes tell whose port it was, with no log of flows.

**A route is invalid. What does a router do?** On IOS XR, nothing by itself: PE1 computes the state, shows it, and
does not use it. `bgp bestpath origin-as use validity` leaves the route out of the selection, and a route policy can
drop it as it arrives. IOS XE leaves it out without being told. Knowing something and doing something about it are two
lines of configuration.

**What has the check proved?** That the origin AS and the length agree with what the holder said. It says nothing
about the ASes in between, so a forged path that ends in the right AS is valid. BGPsec covers the path with one
signature per AS, and ASPA is being standardized for its shape. And a route that nobody spoke for is not-found, not
invalid, and is used.

## 3. How the parts connect

Each row says what a part takes in and what it gives out. The links go to the section that explains the part. First,
the addresses.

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

Then, the routes.

| Part | Where | Takes | Produces |
|---|---|---|---|
| [ROA, validator, VRP](h6-m16-rpki.html#s2-1) | Address holder to the cache | What the holder signed | A list of prefix, maximum length and origin AS |
| [RTR](h6-m16-rpki.html#s2-1) | Cache to router | The VRPs | PE1's own copy of them |
| [Origin validation (ROV)](h6-m16-rpki.html#s2-2) | PE1 | A route received over eBGP and the VRPs | valid, invalid or not-found |
| [Best path](h6-m16-rpki.html#s3-1) | PE1 | The states | No best path for an invalid route |
| [Route policy](h6-m16-rpki.html#s3-2) | PE1, per neighbor | The state as a condition | Invalid routes dropped on receipt |
| [iBGP signalling](h6-m16-rpki.html#s3-3) | PE1 to CGN1 and XLAT1 | The state | An extended community and letters on routers without a cache |
| [BGPsec](h6-m16-rpki.html#s4-2) | Each AS on a path | The path so far and the next AS | One signature per AS |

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
- **Two kinds of `valid`.** The word on the `Origin IGP` line of a BGP route means that the path may be used. The
  origin check is on the line `Origin-AS validity`, or in the letters V, I and N.
- **not-found and invalid.** No VRP covers a not-found route, and it is used. An invalid one is covered, by a VRP that
  it does not match. The holder's own route can be invalid too: 192.0.2.192/26 comes from the right AS and is longer
  than the maximum length.
- **`ESTAB` and a check.** A cache that is up proves that the VRPs arrive. In IOS XR the states need `bgp origin-as
  validation enable` in each address family, and the best path needs another line.
- **A cache that is gone.** The session drops at once and the VRPs stay for a while. On PE1, with a purge time of 60
  seconds, a route was still invalid at 40 seconds and not-found at 75, and not-found routes are used.
- **A state that came by iBGP.** It is the sender's word, and is taken as it stands: PE1 computes none of its own for
  CGN1's 198.51.100.0/28, and shows the one that CGN1 sent. A letter is not proof of a check either: CGN1 shows `V`
  for that route without a cache.

## 5. Where each part is configured

The configuration examples are on the earlier pages. These tables only say which device, and where.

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

| Part | IOS XR (PE1) | IOS XE |
|---|---|---|
| Cache | `router bgp` → `rpki server <address>` → `transport tcp port <port>`, `refresh-time <seconds>` | `router bgp` → `bgp rpki server tcp <address> port <port> refresh <seconds>` |
| States | `address-family …` → `bgp origin-as validation enable`, per address family | Starts with the cache |
| Best path | `address-family …` → `bgp bestpath origin-as use validity` | Nothing to add. `bgp bestpath prefix-validate allow-invalid` makes invalid routes selectable |
| Dropping on receipt | `route-policy` with `if validation-state is invalid then drop`, attached under `neighbor` → `address-family` | A route map, `match rpki` (from the documents; not used on this board) |
| iBGP signalling | `router bgp` → `bgp origin-as validation signal ibgp` (here directly under it; documented under an address family too) | `neighbor … send-community extended`, then `neighbor … announce rpki state`, in the address family. The order counts |

On IOS XE, the NATs of this board are global lines plus a line on each interface. On IOS XR, the origin check is a
block for the cache under the process and two lines under each address family. BGPsec has no row: under `router bgp`,
IOS XRd and IOS XE (IOL) refuse `bgpsec` and `bgp bgpsec`, and no description of it was found in the Cisco documents
searched.

:::note
The outputs and measurements are sourced on each page. The route map `match rpki` comes from the documents. What was
tried and what was only read is listed in the [Appendix](h8-m16-appendix.html).
:::
