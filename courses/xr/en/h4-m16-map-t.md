# M16 — Sharing addresses without a table: MAP-T, MAP-E and DS-Lite

This page lets several customers share one IPv4 address without a table of flows in the provider's network. It follows one connection
out and back through a MAP-T domain, does the address arithmetic by hand, and compares MAP-T with its two relatives, MAP-E and DS-Lite.

It is part of 2.7 of the blueprint, and Task M16-3 uses it. CGN is on [Running out of addresses](h0-m16-cgn.html), and NAT64 with
DNS64 is on [From an IPv6-only side to IPv4](h2-m16-nat64.html).

## 1. What it is good for

### 1.1 The problem: the table at the center

Access segment B carries only IPv6, because an IPv4 address for every customer as well would take addresses that the provider no
longer has. The customers still want to reach IPv4, so IPv4 becomes a service carried across the IPv6 access. The provider has 16
public addresses left for it, 198.51.100.32/28, and there are more than 16 customers.

:::topo
nodes:
  X1: {at: [0, 1], kind: host, label: "X1 (10.0.101.2)"}
  PE1: {at: [2.2, 1], label: "PE1"}
  XLAT1: {at: [4.3, 1], label: "XLAT1"}
  SW2: {at: [6.2, 1], label: "SW2"}
  V6H: {at: [8, 0.2], kind: host, label: "V6H"}
  CE6: {at: [8, 1.8], kind: host, label: "CE6"}
links:
  - {a: X1, b: PE1, label: "IPv4"}
  - {a: PE1, b: XLAT1, label: "IPv4, IPv6"}
  - {a: XLAT1, b: SW2, label: "IPv6 only"}
  - {a: SW2, b: V6H}
  - {a: SW2, b: CE6}
frames:
  - {label: "Access segment B, 2001:db8:b::/64", nodes: [SW2, V6H, CE6]}
:::

Sharing an address means that the address alone no longer says which customer a packet belongs to. Something has to remember it,
and in a CGN that something is the translation table, which has three consequences.

- **The table follows the traffic.** There is an entry for each inside address and port in use, not for each customer.
- **Return packets must meet the entry.** They have to come back through the device that holds it.
- **The answer expires.** When an entry is gone, only a log can say who was using that address and port.

### 1.2 What came before: CGN and its logs

A CGN with a log works. Handing out port blocks (BPA) makes the log smaller, because the block is recorded instead of every entry. The
table itself stays: the provider's device still remembers, entry by entry, which address and port its customers are using.

NAT64 on this segment is in the same position. XLAT1 keeps an entry for every session of V6H. The addresses changed version, and
the bookkeeping came along.

### 1.3 The answer: put the sharing into the addressing

- **A customer gets a fixed set of ports** of one IPv4 address, decided in advance.
- **The address and the set are written into the customer's IPv6 prefix.** Whoever knows the rule can read them back.
- **The device at the edge of the domain computes.** From the IPv4 destination and port of a packet it works out the IPv6
  address of the customer. This device is the **border relay** (BR); XLAT1 is the BR here.
- **The NAT moves to the customer.** The device there, the **customer edge** (CE), translates its own home network and uses only its
  own ports.

This is MAP, Mapping of Address and Port. MAP-T translates the packet and MAP-E encapsulates it. DS-Lite solves the same problem
the other way: it keeps the table at the center and simplifies the customer.

Both kinds are in Japanese homes. JPIX's v6プラス (v6 Plus) carries IPv4 over the IPv6 IPoE access of FLET'S with MAP-E. The home
router does the NAPT, and the address and ports it uses are set automatically by the MAP-E rule. A router maker's technical notes say that
applications that need particular port numbers do not work, and its example lists the usable ports in 15 separate ranges, 4096
apart. Internet Multifeed's transix uses DS-Lite: the NAPT is done in transix's network, and a user gets 1024 ports as standard.

## 2. How it works

The example on this page is one MAP-T domain with one rule: the IPv4 prefix 198.51.100.32/28 and the IPv6 prefix 2001:db8:100::/56
belong together, and 16 customers share each IPv4 address.

Many addresses appear on the way, and they come from four places: the devices themselves, the configuration of the rule, arithmetic
with the rule, and the wiring of this board.

| Address | Where it comes from | What it is |
|---|---|---|
| 10.0.101.2 | X1's own address | A host on the IPv4 side, outside the domain |
| 192.168.0.10 | The own address of a PC in a home | Private. It never leaves the home |
| 198.51.100.32/28 | Configured: the rule (BMR) | The 16 shared addresses |
| 2001:db8:100::/56 | Configured: the rule (BMR) | What every end-user prefix of the domain begins with |
| 2001:db8:46::/64 | Configured: the default mapping rule (DMR) | Where IPv4 addresses outside the domain are written |
| 2001:db8:100:1f::/64 | Delegated to the customer edge (section 2.3). The border relay computes it | The customer edge's end-user prefix. Its last 8 bits say 198.51.100.33 and port set 15 |
| 2001:db8:100:1f:0:c633:6421:f | Computed from the end-user prefix | The customer edge's MAP address: the IPv6 side of its MAP-T packets |
| 2001:db8:46:0:a:65:200:0 | Computed: 10.0.101.2 behind the DMR prefix | X1 as seen from the IPv6 side |
| 2001:db8:b::30 | This board: CE6's own address | The next hop for the whole /56 (section 3.2) |
| 198.51.100.32/27 | This board: a static route on XLAT1 | The covering prefix that brings the packets to XLAT1 (section 3.2) |

The last two rows belong to this board, where CE6 stands in for every customer edge. They appear only in section 3.

### 2.1 Out and back, with nothing to look up

A PC in a home behind a customer edge opens a TCP connection to X1, port 22. This customer edge owns port set 15 of 198.51.100.33.
The first figure follows the first packet out.

:::walk
legend: "Out, from the home to X1. Orange: written on the way. Purple, dashed: only inside a device. Blue-gray: configured in the rule."
rows:
  - {node: PC, kind: host, say: ["~In the home. Opens a TCP connection to X1, port 22"]}
  - {wire: "[[IPv4 192.168.0.10 → 10.0.101.2]] [[TCP 50000 → 22]]"}
  - panel: CE
    sub: customer edge
    items:
      - say: ["**NAPT44**  a source port from its own set: 1984–2047, 3008–3071, …", "[[~IPv4 198.51.100.33 → 10.0.101.2]] [[~TCP 2000 → 22]]"]
      - say: ["**Translate to IPv6**  the source is its own MAP address, and X1 is written behind the DMR prefix"]
  - wire:
      - "[[!IPv6 2001:db8:100:1f:0:c633:6421:f]] _source"
      - "[[!→ 2001:db8:46:0:a:65:200:0]] [[TCP 2000 → 22]]"
  - panel: XLAT1
    sub: border relay
    items:
      - say: ["**Check the source**  port 2000 is in the port set of the source address", "~The last 4 bits of 1f are PSID 15. A port outside the set is dropped, counted, and answered with an ICMPv6 error"]
      - say: ["**Translate to IPv4**  198.51.100.33 comes out of the source, 10.0.101.2 out of the destination"]
  - {wire: "[[!IPv4 198.51.100.33 → 10.0.101.2]] [[TCP 2000 → 22]] _via PE1"}
  - {node: X1, kind: host, say: ["~Sees 198.51.100.33, port 2000"]}
:::

The answer comes back the same way. The border relay has no entry for this connection, and does not need one.

:::walk
legend: "Back, from X1 to the home. Orange: written on the way. Blue-gray: configured in the rule."
rows:
  - {node: X1, kind: host, say: ["~Answers 198.51.100.33, port 2000"]}
  - {wire: "[[IPv4 10.0.101.2 → 198.51.100.33]] [[TCP 22 → 2000]] _via PE1"}
  - panel: XLAT1
    sub: border relay
    items:
      - say: ["**Which rule?**  198.51.100.33 is inside the rule's IPv4 prefix", "[[=198.51.100.32/28]]"]
      - say: ["**Compute the destination**  from the address and the port (section 2.2)", "[[=2001:db8:100::/56]] ~the rule's IPv6 prefix", "[[!1f]] ~EA bits: 0001, the suffix of .33, and 1111, the PSID of port 2000", "[[!0:c633:6421:f]] ~interface ID: 0, then 198.51.100.33, then the PSID"]
      - say: ["**Compute the source**  10.0.101.2 written behind the DMR prefix", "[[=2001:db8:46::/64]]"]
  - wire:
      - "[[!IPv6 2001:db8:46:0:a:65:200:0]] _source"
      - "[[!→ 2001:db8:100:1f:0:c633:6421:f]] [[TCP 22 → 2000]]"
  - panel: CE
    sub: customer edge
    items:
      - say: ["**Accept**  port 2000 is in its own set. A port outside it is dropped and counted"]
      - say: ["**Translate to IPv4, then NAPT44**  its table gives back 192.168.0.10, port 50000"]
  - {wire: "[[!IPv4 10.0.101.2 → 192.168.0.10]] [[!TCP 22 → 50000]]"}
  - {node: PC, kind: host, say: ["~Gets its answer"]}
  - aside: "The same address, port 1088"
    say: ["~→ 2001:db8:100:11:0:c633:6421:1, in the prefix of a different customer edge"]
:::

The only table on the way is the one in the customer edge, for one household. The border relay worked out both directions from the
rule. On the way back, the destination address and port were the whole question. While the connection was open,
`show nat64 translations` on the border relay listed nothing, which is exactly what it has to remember.

On the subscriber link, the first packet of the answer looks like this.

```console
13:20:00.384275 IP6 2001:db8:46:0:a:65:200:0 > 2001:db8:100:1f:0:c633:6421:f: frag (0|36) 22 > 2000: Flags [S.], seq 51717828, ack 1527421092, win 65535, options [mss 1460,sackOK,nop,nop,wscale 2,eol], length 0
```

- **Both addresses are computed.** Neither existed in the packet that X1 sent, and neither was assigned to XLAT1.
- **The ports are those of the connection.** X1 answers from port 22 to port 2000, and both are unchanged here. A stateless
  translation rewrites the addresses; the border relay reads the port and leaves it alone.
- **`frag (0|36)` is an IPv6 Fragment Header, not a piece.** Its offset is 0 and it covers 36 bytes: a TCP header of 20 bytes and
  16 bytes of options, which is the whole segment. The header adds 8 bytes to the packet.

Because nothing is remembered, any border relay with the same rule gives the same answer, and the return packet may use another
one. There is no table to fall out of step with, since there is no table.

### 2.2 The arithmetic

**The address and the port share a field.** The rule leaves some bits of the IPv6 prefix open, called the **EA bits** (embedded
address). They hold the rest of the IPv4 address and then the **PSID** (port set identifier), the number of the customer's port set.

- IPv4 suffix: 32 − 28 = **4 bits** (which of the 16 addresses).
- PSID: 16 = 2⁴ customers per address, so **4 bits** (which of the 16 customers).
- EA bits: 4 + 4 = **8**. The rule's IPv6 prefix is /56, so a customer's **end-user prefix** is 56 + 8 = **/64**.

The domain therefore holds 16 × 16 = 256 customer edges.

**The PSID is cut out of the port number.** The 16 bits of a port are split into an offset A, the PSID, and the rest j. The default
offset is 6 bits, and A must be greater than 0. That excludes exactly the ports 0–1023, whatever the PSID is. With 4 bits for
the PSID, 16 − 6 − 4 = 6 bits remain for j.

```
           A (6)    PSID (4)   j (6)
port 2000  000001   1111       010000     A = 1   PSID = 15   j = 16
port 5000  000100   1110       001000     A = 4   PSID = 14   j = 8
port 1088  000001   0001       000000     A = 1   PSID = 1    j = 0
```

**As a formula**, with the share ratio R = 16 and M = 2⁶ = 64 contiguous ports: P = R × M × A + M × PSID + j. R × M is 1024, so
each step of A moves 1024 ports.

- 2000 = 1024 × 1 + 64 × 15 + 16
- 5000 = 1024 × 4 + 64 × 14 + 8
- 1088 = 1024 × 1 + 64 × 1 + 0

**The port set of PSID 15** is every port for which the middle bits are 1111. With A = 1 the range starts at 1024 + 960 = **1984** and
has 64 ports, so 2000 is the 17th port of the first range.

| A | Ports of PSID 15 |
|---|---|
| 1 | 1984–2047 |
| 2 | 3008–3071 |
| 3 | 4032–4095 |
| … | one range every 1024 ports |
| 63 | 65472–65535 |

A runs from 1 to 63, so the customer gets 63 × 64 = **4,032 ports**. All 16 customers get the same number: 16 × 4,032 = 64,512 =
65,536 − 1,024. There is no way to lend one or to borrow one.

**From port to prefix.** For 198.51.100.33 the suffix is 33 − 32 = 1, or `0001`. Put the PSID after it, and put the 8 bits into the
last 8 bits of the /64.

| Destination | Suffix and PSID | Hexadecimal | End-user prefix | Computed destination |
|---|---|---|---|---|
| 198.51.100.33, port 2000 | `0001` `1111` | 1f | 2001:db8:100:1f::/64 | 2001:db8:100:1f:0:c633:6421:f |
| 198.51.100.33, port 5000 | `0001` `1110` | 1e | 2001:db8:100:1e::/64 | 2001:db8:100:1e:0:c633:6421:e |
| 198.51.100.33, port 1088 | `0001` `0001` | 11 | 2001:db8:100:11::/64 | 2001:db8:100:11:0:c633:6421:1 |

The three packets on the link carried exactly these destinations.

```console
12:52:34.734408 IP6 2001:db8:46:0:a:65:200:0 > 2001:db8:100:1f:0:c633:6421:f: frag (0|32) 40450 > 2000: Flags [S], seq 2357246848, win 65535, options [mss 1460,sackOK,nop,nop,wscale 2,eol], length 0
12:52:36.741379 IP6 2001:db8:46:0:a:65:200:0 > 2001:db8:100:1e:0:c633:6421:e: frag (0|32) 44547 > 5000: Flags [S], seq 4256831238, win 65535, options [mss 1460,sackOK,nop,nop,wscale 2,eol], length 0
12:52:38.862471 IP6 2001:db8:46:0:a:65:200:0 > 2001:db8:100:11:0:c633:6421:1: frag (0|32) 39940 > 1088: Flags [S], seq 2498696112, win 65535, options [mss 1460,sackOK,nop,nop,wscale 2,eol], length 0
```

**The interface identifier** fills the lower 64 bits: 16 zero bits, the 32 bits of the IPv4 address, and the PSID padded to 16 bits.
198.51.100.33 is `c633:6421` in hexadecimal, so the lower half is `0:c633:6421:f`. The customer edge can rebuild it from its own
prefix and the rule.

**The source follows the default mapping rule (DMR).** An IPv4 address outside the domain is embedded behind the DMR prefix in the
RFC 6052 format. For a /64, bits 64 to 71 stay zero, the four bytes of the IPv4 address follow, and the last 24 bits are zero.

```
10.0.101.2                          =  0a 00 65 02
2001:db8:46:0  +  00 0a 00 65 02 00 00 00
2001:db8:46:0:a:65:200:0               groups: 000a 0065 0200 0000
```

The zero byte shifts the address by one byte, so the groups do not line up with the dotted form. It is the same address, read
in a less friendly place.

**An echo has no port.** A ping carries an identifier instead. RFC 7599 says that the border relay should use the identifier of an ICMP query as a
substitute for the destination port when the address is shared. The identifiers of IPv4 pings on this board are small numbers: CGN1's
NAT table shows 76 for a ping from CPE2, and X1 runs the same software. Put 76 into the formula and A is 0, a value that no
customer edge owns.

For an address that is not shared, the RFC has the border relay map the packet without port information, so a ping to it should be
translated. With share ratio 1, three pings from X1 to 198.51.100.33 were sent, and the border relay's drop counter stood at 3
(excerpt). The display does not say which packets it counts, so whether this device differs from the RFC was not resolved.

```console
      Packets dropped: 3
```

On this board a ping is not a test of MAP in any case, because nothing behind the prefix answers. A TCP connection to a port from 1024
upward is one, because the customer side can count it.

### 2.3 MAP-E, and what the customer edge does

The rule is the same for MAP-E. The difference is how the packet crosses the IPv6 network.

| | MAP-T | MAP-E |
|---|---|---|
| On the IPv6 network | One IPv6 packet, made from the IPv4 packet | An IPv4 packet inside an IPv6 packet |
| Extra bytes, typically | 20 | 40 |
| The IPv4 header | Rebuilt on the far side | Arrives as it was |
| A destination outside the domain | Embedded in the DMR prefix | The BR's IPv6 address |
| Reading TCP ports in the IPv6 network | After the IPv6 header (here after a Fragment Header) | Inside the inner packet |

MAP-T is preferred where encapsulation overhead or the operation of the IPv6 network (classifying by protocol header, IPv6-only servers) rules
out MAP-E. MAP-E keeps the IPv4 header whole, and MAP-T is not lossless: a combination of the DF and MF flags is lost across the
two translations.

The customer edge works the same way in both. It is documented in the RFCs as follows, and the figures of section 2.1 follow the
same steps.

1. **NAPT44 first.** A packet from the home is translated to the shared address, with a source port inside the CE's port set.
2. **Then MAP-T translates, or MAP-E encapsulates.** The IPv6 source is the CE's MAP address from section 2.2. For MAP-T the destination is
   the DMR prefix with the IPv4 destination embedded.
3. **On the way back, the CE accepts only what is its own.** A MAP-T CE silently drops a packet whose destination port is outside its
   set, and counts it. A MAP-E CE drops a packet whose inner IPv4 destination is not its own.

The BR checks the other direction: the port set that belongs to the IPv6 source address of a packet must contain the packet's
source port. Otherwise the packet is dropped and counted. In the figure of the way out in section 2.1, it is the first step of the border
relay.

The bindings of NAPT44 live in the CE, one table for one household. The state did not vanish. It moved to where there is only one
customer to remember.

A rule that all CEs use for traffic among themselves is the forwarding mapping rule (FMR). Without one, the domain is hub and spoke:
traffic from one CE to another goes through the BR. The rule can be given to the CE by DHCPv6 options, and the prefix by DHCPv6
prefix delegation.

### 2.4 DS-Lite: the table stays, the tunnel does the sorting

DS-Lite has a smaller idea of the customer. The customer device is the **B4**. It encapsulates IPv4 in an IPv6 tunnel (a
softwire) and sends it to the provider's **AFTR**, which ends the tunnels and runs the NAT44. The home network does not run NAT:
the RFC says the B4 should not, to avoid double NAT.

Private addresses may repeat among customers. The AFTR sorts them out by extending the binding table with the IPv6 source address
of the tunnel.

| Entry in the AFTR | Value (RFC 6333, a home router as the B4) |
|---|---|
| Softwire, IPv4, protocol, port | 2001:db8:0:1::1 / 10.0.0.1 / TCP / 10000 |
| Public IPv4, protocol, port | 192.0.2.1 / TCP / 5000 |

The well-known range 192.0.0.0/29 is for the ends of the tunnel. 192.0.0.1 is the AFTR, and 192.0.0.2 is the B4. Where the host
itself is the B4, every host uses the same 192.0.0.2, because the IPv6 address already tells them apart.

Compared with MAP, the table is back, in the AFTR, and so is the log. In exchange, customers share one pool, and the customer device
is simple. The pool needs a guard, though: the RFC asks the AFTR to limit the ports of one customer. The tunnel adds 40 bytes, so the link MTU has to be raised, or the packets fragmented
after encapsulation.

## 3. Configuration and output

### 3.1 The border relay

Seven parts of the configuration act on the packet, in this order. The figure follows the first of the three packets in section 2.2. Put the pointer on a
blue number (on a phone, tap it) to see its lines. ① and ⑦ are the routes in section 3.2; NAT64 already put ② on the interfaces.

:::walk
legend: "X1's packet to port 2000 of 198.51.100.33 (section 2.2), through XLAT1. Orange: written here. Blue numbers: the configuration lines."
rows:
  - {wire: "[[IPv4 10.0.101.2 → 198.51.100.33]] [[TCP 40450 → 2000]] _from PE1"}
  - panel: XLAT1
    sub: border relay
    items:
      - ref: 1
        head: "**Attract it** `ip route 198.51.100.32 …` and `network …`"
        say: ["The covering /27 is advertised in iBGP, so PE1 sends the packet here"]
      - ref: 2
        head: "**Translate on this interface** `nat64 enable`"
        say: ["On both sides: the IPv4 packet comes in on Gi2 and the IPv6 packet leaves on Gi1"]
      - ref: 3
        head: "**Find the rule** `ipv4-prefix 198.51.100.32/28`"
        match:
          - ["198.51.100.32/28", true, "198.51.100.33: suffix 1"]
      - ref: 4
        head: "**Read the port** `port-parameters share-ratio 16`"
        say: ["4 bits of the port are the PSID: 2000 → 15"]
      - ref: 5
        head: "**Write the destination** `ipv6-prefix 2001:db8:100::/56`"
        say: ["[[!2001:db8:100:1f:0:c633:6421:f]]"]
      - ref: 6
        head: "**Write the source** `default-mapping-rule 2001:db8:46::/64`"
        say: ["[[!2001:db8:46:0:a:65:200:0]]"]
      - ref: 7
        head: "**Send it on** `ipv6 route 2001:db8:100::/56 …`"
        say: ["The whole /56 goes to the subscriber side"]
  - {wire: ["[[!IPv6 2001:db8:46:0:a:65:200:0]] _source", "[[!→ 2001:db8:100:1f:0:c633:6421:f]] [[TCP 40450 → 2000]] _to CE6"]}
  - aside: "With share ratio 1 in ④ (whole addresses)"
    say: ["~No PSID bits, so the port is not part of the address: 2001:db8:100:10:0:c633:6421:0"]
:::

The parts of a domain, without values, are these. The order matters in one place: the guide says to configure the default mapping
rule before the basic mapping rule.

:::config The parts of a MAP-T domain on the border relay
nat64 map-t domain <number>                        ## One domain: one set of rules
 default-mapping-rule <IPv6 prefix>                ## Where outside IPv4 addresses are embedded (DMR)
 basic-mapping-rule                                ## The rule that the customer edges share (BMR)
  ipv6-prefix <prefix>                             ## The part of the end-user prefix that is common to all
  ipv4-prefix <prefix>                             ## The shared addresses
  port-parameters share-ratio <number>             ## Customer edges per address; the port set follows
interface <name>
 nat64 enable                                      ## On the IPv4 side and on the IPv6 side
:::

:::config XLAT1 — a MAP-T domain for 198.51.100.32/28, 16 customer edges per address
nat64 map-t domain 1                               ## The domain
 default-mapping-rule 2001:db8:46::/64             ## ⑥ Outside IPv4 addresses are embedded here
 basic-mapping-rule                                ## The rule
  ipv6-prefix 2001:db8:100::/56                    ## ⑤ The common part of the end-user prefix: 64 - 4 - 4 = 56 bits
  ipv4-prefix 198.51.100.32/28                     ## ③ The 16 shared addresses
  port-parameters share-ratio 16                   ## ④ 16 customer edges per address: a 4-bit PSID
 exit                                              ## Leave the rule
exit                                               ## Leave the domain
interface GigabitEthernet1                         ## Toward the subscribers (IPv6)
 nat64 enable                                      ## ② Translate packets on this interface
exit
interface GigabitEthernet2                         ## Toward PE1 (IPv4)
 nat64 enable                                      ## ② The same on the other side
exit
:::

Nowhere does the configuration say that the EA bits are 8 bits long, or that the end-user prefix is /64. Both follow from the two
prefix lengths and the share ratio. The end-user prefix itself is not configured on the border relay either; it is computed from
each packet.

`show nat64 map-t domain 1` shows the result, and the numbers of section 2.2 can be read from it or computed from it.

```console
MAP-T Domain 1
   Mode MAP
   Default-mapping-rule
      Ip-v6-prefix 2001:DB8:46::/64
   Basic-mapping-rule
      Ip-v6-prefix 2001:DB8:100::/56
      Ip-v4-prefix 198.51.100.32/28
      Port-parameters
         Share-ratio 16   Contiguous-ports 64   Start-port 1024
         Share-ratio-bits 4   Contiguous-ports-bits 6   Port-offset-bits 6
```

| In the output | In section 2.2 |
|---|---|
| `Share-ratio 16`, `Share-ratio-bits 4` | R = 2⁴: the PSID is 4 bits |
| `Contiguous-ports 64`, `Contiguous-ports-bits 6` | M = 2⁶: j is 6 bits |
| `Port-offset-bits 6` | A is 6 bits: 4 + 6 + 6 = 16 |
| `Start-port 1024` | The first port that any customer can own (A = 1, PSID 0, j = 0) |
| `Ip-v6-prefix` /56, `Ip-v4-prefix` /28 | EA bits = (32 − 28) + 4 = 8, so the end-user prefix is /64 |

With `share-ratio 1` and the same prefixes, the same display reads as follows (excerpt). The share-ratio bits are 0, the contiguous
ports become 1024, and the offset stays 6. The destination was 2001:db8:100:10:0:c633:6421:0, with the PSID field 0 and an end-user prefix
of /60.

```console
         Share-ratio 1   Contiguous-ports 1024   Start-port 1024
         Share-ratio-bits 0   Contiguous-ports-bits 10   Port-offset-bits 6
```

### 3.2 The route that the border relay installs

When the rule is configured, XLAT1 has a route for the rule's IPv4 prefix. It points to NVI0, where the translation happens.

```console
Routing entry for 198.51.100.32/28
  Known via "static", distance 1, metric 0
  Routing Descriptor Blocks:
  * 128.0.1.0, via NVI0
      Route metric is 0, traffic share count is 1
```

You do not write this route. What you do write is the way for packets to reach XLAT1, and the way to send the computed packets to
the subscribers. Both were on the board before the rule. On this board CE6 stands in for all 256 customer edges, so the whole
/56 points to CE6's address, 2001:db8:b::30.

:::config XLAT1 — attract the packets, and send on the translated ones
ip route 198.51.100.32 255.255.255.224 Null0              ## ① A covering /27, shorter than the rule's /28
ipv6 route 2001:db8:100::/56 2001:db8:b::30               ## ⑦ Every end-user prefix of the domain lies behind CE6
router bgp 65000
 address-family ipv4
  network 198.51.100.32 mask 255.255.255.224              ## ① Advertises the /27 in iBGP
 exit-address-family
:::

The /27 is there for two reasons.

- **The rule's own prefix does not go into BGP.** With `network 198.51.100.32 mask 255.255.255.240`, BGP finds the NVI0 route, whose
  next hop 128.0.1.0 it shows as `(inaccessible)`. The table says `no best path`, and nothing is advertised.
- **A Null0 route for the same /28 competes with the NVI0 route.** Both are static with distance 1, so they share the traffic at
  equal cost. With both routes in place, the MAP counters stayed at 0; the likely place for the
  flows is Null0 (excerpt).

```console
    directly connected, via Null0
      Route metric is 0, traffic share count is 1
  * 128.0.1.0, via NVI0
      Route metric is 0, traffic share count is 1
```

A shorter prefix avoids both. Packets for the /28 match the NVI0 route, which is more specific. Only addresses 198.51.100.48 to 198.51.100.63,
the part of the /27 that the rule does not cover, reach the Null0 route.

### 3.3 Watching from the customer side

The border relay can count, but it does not show where a packet landed. CE6 counts arrivals with an access list that names
the computed address exactly; this is the list for the values of this page.

:::config CE6 — a counter for each kind of arrival
ipv6 access-list MAP-COUNT
 permit tcp any host 2001:db8:100:1f:0:c633:6421:f    ## TCP to the MAP address of the CE: .33, PSID 15
 permit udp any host 2001:db8:100:1f:0:c633:6421:f    ## The same for UDP
 permit ipv6 any 2001:db8:100::/56                    ## Anything else in the domain's prefix
 permit ipv6 any any                                  ## Everything else on the segment
interface Ethernet0/0
 ipv6 traffic-filter MAP-COUNT in                     ## Counts what comes in, and drops nothing
:::

Clear the counters and open a TCP connection from X1 to port 2000 of 198.51.100.33. The first entry counts.

```console
IPv6 access list MAP-COUNT
    permit tcp any host 2001:DB8:100:1F:0:C633:6421:F (3 matches) sequence 10
    permit udp any host 2001:DB8:100:1F:0:C633:6421:F sequence 20
    permit ipv6 any 2001:DB8:100::/56 sequence 30
    permit ipv6 any any (1 match) sequence 40
```

Then clear them and try port 1088. The address is the same, but the packets go to the prefix of another customer edge.

```console
IPv6 access list MAP-COUNT
    permit tcp any host 2001:DB8:100:1F:0:C633:6421:F sequence 10
    permit udp any host 2001:DB8:100:1F:0:C633:6421:F sequence 20
    permit ipv6 any 2001:DB8:100::/56 (3 matches) sequence 30
    permit ipv6 any any (3 matches) sequence 40
```

- **3 matches are one attempt.** Nothing answers, so X1 sends the same SYN again after 2, 6 and 14 seconds. The connection was cut
  after 12 seconds, which leaves 3 packets.
- **The exact entry is the proof.** A match on the first line means that the border relay produced this very address. The /56
  entry only says "somewhere in the domain".
- **The TCP entry matched.** The packet is translated like the one in section 2.1, which carries a Fragment Header.

## 4. MAP-T, MAP-E and DS-Lite side by side

### 4.1 The three methods

| | MAP-T | MAP-E | DS-Lite |
|---|---|---|---|
| On the IPv6 access | Translated to IPv6 | IPv4 in IPv6 | IPv4 in IPv6 |
| Who does the NAT44 | The CE, within its port set | The CE, within its port set | The AFTR |
| Table of flows | In the CE | In the CE | In the AFTR |
| Sharing an address | A fixed port set per CE | A fixed port set per CE | One pool, with a port limit per customer |
| How the customer is found | Computed from address and port | Computed from address and port | Looked up in the NAT table, which holds the tunnel's IPv6 address |
| What the CE does | NAPT44 and translation | NAPT44 and encapsulation | Encapsulation only (B4) |
| What the provider's device does | BR: translates, stateless | BR: decapsulates, stateless | AFTR: ends the tunnels, runs the NAT44 |
| Tells where an address and port belong | The rule and the record of prefixes | The rule and the record of prefixes | The NAT table, or its log |
| Extra bytes, typically | 20 | 40 | 40 |
| Standard | RFC 7599 | RFC 7597 | RFC 6333 |

The question that separates them is short: where is the NAT, and is the center asked to remember anything? MAP answers "at the customer,
and no". DS-Lite answers "at the center, and yes".

### 4.2 Where each role is documented

| Platform | What is documented |
|---|---|
| IOS XE | MAP-T as the BR, which is the default mode of the feature. MAP-T as the CE: the guide says it is not supported, and also gives a CE configuration. MAP-E as the CE, from release 17.2.1. DS-Lite: not found in the NAT guide |
| ASR 9000 | MAP-T and MAP-E inline on line cards. DS-Lite (AFTR), NAT44 and NAT64 on the CGN service card (VSM), 32-bit IOS XR only |
| XRv 9000, XRd | The data sheets do not mention NAT, CGN, NAT64, MAP or DS-Lite. XRd rejects `service cgn` and `service cgv6` |

On this board the border relay is IOS XE on Catalyst 8000V, and the customer side is a counter. No device plays the AFTR.

## 5. Pitfalls

- **The prefix length is counted from the wrong end**: the rule's IPv6 prefix is the end-user prefix minus the EA bits (64 − 8 = 56),
  not the length that looks tidy. Change the share ratio and the length changes with it.
- **Ping as a test**: for a shared address, an identifier below 1024 has no owner in the port arithmetic, and on this board nothing behind
  the prefix answers. Test with TCP or UDP from 1024 upward.
- **The same prefix to Null0**: it becomes an equal-cost partner of the NVI0 route, and the flows that take it are lost. Advertise a shorter prefix.
- **A prefix with nobody behind it**: if the device at the end of the IPv6 route has no such address and a default route back, the packet circulates
  until the hop limit runs out. One SYN that arrived with hop limit 253 is counted at 253, 251, … 1, which is 127 times. Three
  SYNs gave 381 matches on the same entry. A route to Null0 for the prefix on that device ends it.
- **The displays and the RFC use different words**: `Share-ratio-bits` is the PSID length, and the EA bits are not displayed. Compute them.

For the exam, 2.7 asks you to describe NAT44, NAT64, CGNAT, MAP-T and DS-Lite, so be able to say for each method where the state is, who does the NAT, and whether the
packet is translated or encapsulated; the arithmetic is what makes "stateless" more than a word.

Do Task M16-3. As it starts, XLAT1 advertises 198.51.100.32/27 and has a route to 2001:db8:100::/56 through CE6, as in section 3.2, but no rule. The task uses values different from the ones on
this page.

<p class="tolab"><a href="/_learn?id=XRT-19&amp;step=m16t3">Open Task M16-3 in the workspace</a> — <a href="h5-m16-practice-3.html">The task</a></p>

:::note
The packets of section 2.1 were captured on a third board, made for it: the border relay and X1 of the same versions, the same rule and X1
address, X1 connected directly to the border relay (no PE1), and a customer edge on Ubuntu 24.04 with Jool 4.2.0-rc3, a release candidate and
the first version with MAP-T. Jool only translates; the NAPT44 was iptables in a separate network namespace, and a third namespace was the PC.
X1 (IOL 17.15) refused connections to its HTTP server even over plain IPv4, so the PC connected to port 22 (SSH). The NAPT44 was given only
port 2000, so that sections 2.1 and 2.2 use the same port; with the range 1984–2047 it chose ports such as 1994, 2003 and 2040. The ports did not
change across the customer edge's translation or the border relay's; only the NAPT44 changed them. Packets sent from the customer edge's MAP
address without Jool, with source ports 5000 (PSID 14) and 1000, were dropped by the border relay, counted in `Packets dropped` of the interface,
and answered with ICMPv6 Destination Unreachable, code 5 (source address failed ingress/egress policy). Jool itself did not translate a packet
from its NAPT44 whose port was outside its set. The customer edge's check of the destination port was not tried.
The packets of section 2.2 were captured on a second board with the same versions, prefixes and X1 address, but a different layout: one access
segment 2001:db8:a::/64, CE6 at 2001:db8:a::30, and one Catalyst 8000V 17.15.1a that was the CGN and the BR at once (IOS XE 17.15 as X1 and
CE6, IOS XRd 26.1.1 as PE1). The IPv4 packets of X1 were not captured there. The output of
sections 3.1 to 3.3 comes from the board of this unit, with the same versions; the output for share ratio 1, the Null0 route and the BGP
result come from the second board.
The drop counter in section 2.2 was read after three pings and three TCP SYNs with share ratio 1. The identifiers of the pings were not recorded. The 381
matches in section 5 were recorded before CE6 had a route for the prefix to Null0.
CE6 (IOL 17.15) accepted the CE configuration on the second board, and its MAP-T counters stayed at 0 in both directions. The reason was not looked for;
the customer edge of the third board is Linux for that reason.
The Fragment Header: RFC 7599 refers to RFC 6145, in which a translator should include one when the IPv4 sender does not set DF. RFC 7915, which obsoletes it,
says it must not for packets that are not fragmented. Measured on the unit's board with NAT64 traffic, the Catalyst 8000V 17.15.1a adds it by default to
unfragmented packets whose IPv4 packet had DF unset, and `nat64 settings fragmentation header disable` removes it (NAT64 page, section 3.2).
The answers of X1 in section 2.1 had DF unset and carried one, and Jool accepted them. MAP-T with that setting was not tried.
Sources: RFC 7597 (MAP-E; the algorithm, the interface identifier and the examples in appendices A and B), RFC 7599 (MAP-T; translation,
DMR, ICMP, CE and BR behavior), RFC 6333 (DS-Lite; sections 4.2, 5.3, 5.7, 6.3, 6.5, 6.6, 8.4, 11 and appendices B.1.2 and B.2.2), RFC 7598 (DHCPv6
options for MAP), RFC 6052 (embedded addresses), RFC 7915 and RFC 6145 (stateless translation), RFC 4443 (ICMPv6, code 5). Cisco IOS XE 17.x IP Addressing: NAT Configuration Guide, "Mapping of Address and Port Using Translation"
(BR and CE, DMR before BMR, FMR not supported) and "Mapping of Address and Port Using Encapsulation" (MAP-E CE); ASR 9000 CGv6
Configuration Guide 26.x; data sheets of XRv 9000 and XRd. All read in November 2026.
v6プラス: Yamaha, "v6プラス対応機能" (technical documents of the RT series, $Date 2026/11/17). transix: Internet Multifeed,
"IPv4 over IPv6接続「DS-Lite」" and "オプションサービス" on the transix site. Jool: "MAP-T" and "MAP-T Run" in the Jool documentation,
and the source of 4.2.0-rc3. Read in December 2026.
:::
