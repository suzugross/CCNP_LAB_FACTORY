# M16 add-on — MAP-E from home: the rule, your ports and the tunnel

This page follows MAP-E from the side of a home router, the way most homes in Japan meet it. It works out a home's address, ports and
tunnel source from the provider's rule, follows one connection out and back, and configures a Catalyst 8000V as the home router.

It continues [Sharing addresses](h4-m16-map-t.html), which compares MAP-T, MAP-E and DS-Lite from the side of the border relay. Lab
XRT-20 uses this page.

## 1. What it is good for

### 1.1 The problem: IPv6 to the home, IPv4 still wanted

The access network delivers IPv6 to the home natively: a /56 is delegated to the home router, and the PCs behind it use IPv6 without help.
The web is not all IPv6, though, and the provider has far fewer IPv4 addresses than homes. On this board one address,
198.51.100.200, serves two homes, and the rule would let 256 homes share it.

:::topo
nodes:
  H1: {at: [0, 0], kind: host, label: "H1 (192.168.1.10)"}
  CE1: {at: [2.4, 0], label: "CE1 (home 1)"}
  CE2: {at: [2.4, 1.6], kind: host, label: "CE2 (home 2)"}
  BR1: {at: [5.0, 0.8], label: "BR1 (provider)"}
  SRV: {at: [7.6, 0.8], kind: host, label: "SRV (203.0.113.1)"}
links:
  - {a: H1, b: CE1, label: "IPv4, IPv6"}
  - {a: CE1, b: BR1, label: "IPv6 only"}
  - {a: CE2, b: BR1, label: "IPv6 only"}
  - {a: BR1, b: SRV, label: "IPv4, IPv6"}
:::

The home's IPv4 has to cross an access network that carries only IPv6, and it has to share an address with the neighbors without anyone
in the middle keeping a list of who is who.

### 1.2 The answer: the home router does the NAT, with its own share of the ports

MAP-E gives each home router (customer edge, CE) a fixed slice of one shared address: the address and a set of ports. The CE does the
NAT44 for its home, picks ports only from its set, wraps the IPv4 packet in IPv6 and sends it to the border relay (BR). The BR unwraps
it. On the way back, the BR reads the destination address and port, computes which home owns them, and wraps the packet toward that home.

Nobody in the provider's network remembers a flow. The only NAT table belongs to the home, which already had one. DS-Lite, the other method
seen in Japan, keeps the NAT in the provider's network instead ([Sharing addresses, section 4](h4-m16-map-t.html#s4-1)).

## 2. How it works

### 2.1 The rule makes the address yours

The provider gives every home the same rule. On this board:

| Part of the rule | Value |
|---|---|
| Rule IPv6 prefix | 2001:db8:4000::/40 |
| Rule IPv4 prefix | 198.51.100.0/24 |
| EA-bit length | 16 |
| PSID offset | 4 bits |
| Border relay | 2001:db8:ff::1 |

The length /40 follows from three things the provider decided: 256 shared addresses, 256 homes per address, and a /56 for each home. How they lead to it is at the start of [Sharing addresses, section 2.2](h4-m16-map-t.html#s2-2).

What makes the rule yours is the prefix delegated to your home, 2001:db8:40c8:1200::/56. The 16 bits after the rule's /40 are the
**EA bits**: the end of the IPv4 address, then the **PSID** (port set identifier).

| Bits | Value | Meaning |
|---|---|---|
| 0–39 | 2001:db8:40 | The rule's IPv6 prefix |
| 40–47 | c8 = 200 | The end of the IPv4 address: 198.51.100.**200** |
| 48–55 | 12 = 18 | The PSID: port set **18** |
| 56–63 | 00 | The first /64 of the /56 |

The **MAP address** is the address that the home's tunnel uses. RFC 7597 builds it from the first /64 of the delegated prefix and an
interface identifier: 16 zero bits, the IPv4 address, and the PSID.

| Part | Value |
|---|---|
| First /64 | 2001:db8:40c8:1200 |
| Interface identifier | 0 : c633:64c8 (198.51.100.200) : 12 (PSID 18) |
| MAP address | **2001:db8:40c8:1200:0:c633:64c8:12** |

The BR sends everything for home 1 to this address, so the home router has to own it. On this board it goes on CE1's WAN interface, next
to the address that the provider assigned.

### 2.2 Your ports

A port number has 16 bits. With an offset of 4 bits and a PSID of 8 bits, 4 bits are left for the position inside a range:

| Bits of a port | 4 bits (A) | 8 bits (PSID) | 4 bits (j) |
|---|---|---|---|
| Meaning | Which range | Whose range | Which port in it |

A = 0 would be the ports 0 to 4095, which nobody gets. A = 1 to 15 gives 15 ranges, 4096 apart, of 16 ports each: **240 ports** per home.

| A | Ports of PSID 18 (home 1) | Ports of PSID 19 (home 2) |
|---|---|---|
| 1 | 4384–4399 | 4400–4415 |
| 2 | 8480–8495 | 8496–8511 |
| … | … | … |
| 15 | 61728–61743 | 61744–61759 |

The neighbor's ports start right after yours. 240 ports are enough for a household until something opens connections by the hundred.

The [MAP Calculator](/_tools/map-calc/?preset=xrt20&lang=en) opens with the rule of this board. Change the PSID or the offset to see
where your ports move.

### 2.3 One connection out and back

H1 fetches a page from SRV. The values are those of one connection on the board.

:::walk
legend: "Out from H1 and back. Orange: written on the way. Purple, dashed: only inside a device. Blue-gray: from the rule."
rows:
  - {node: H1, kind: host, say: ["~Opens a TCP connection to 203.0.113.1, port 80"]}
  - {wire: "[[IPv4 192.168.1.10 → 203.0.113.1]] [[TCP 48050 → 80]]"}
  - panel: CE1
    sub: home router (CE)
    items:
      - say: ["**NAPT44**  a source port from the set of PSID 18", "[[~IPv4 198.51.100.200 → 203.0.113.1]] [[~TCP 4388 → 80]]"]
      - say: ["**Wrap in IPv6**  from the MAP address to the border relay"]
  - wire:
      - "[[!IPv6 2001:db8:40c8:1200:0:c633:64c8:12]] _source"
      - "[[!→ 2001:db8:ff::1]] _IPv4 inside, unchanged"
  - panel: BR1
    sub: border relay
    items:
      - say: ["**Unwrap**  the IPv4 packet goes on as it was"]
  - {wire: "[[IPv4 198.51.100.200 → 203.0.113.1]] [[TCP 4388 → 80]]"}
  - {node: SRV, kind: host, say: ["~Answers 198.51.100.200, port 4388"]}
  - panel: BR1
    sub: on the way back
    items:
      - say: ["**Which home?**  port 4388 is in the set of PSID 18", "[[=2001:db8:4000::/40]] [[!c8]] [[!12]]"]
      - say: ["**Wrap in IPv6**  to the MAP address of home 1"]
  - wire:
      - "[[!IPv6 2001:db8:ff::1]] _source"
      - "[[!→ 2001:db8:40c8:1200:0:c633:64c8:12]]"
  - panel: CE1
    sub: home router (CE)
    items:
      - say: ["**Unwrap, then NAPT44**  its table gives back 192.168.1.10, port 48050"]
  - {node: H1, kind: host, say: ["~Gets its answer"]}
:::

The border relay never looked anything up. It read the port, did the arithmetic of section 2.2, and the arithmetic said home 1.
On the access link the first packet looks like this; the IPv4 packet rides inside, untouched:

```console
15:25:33.992975 IP6 (hlim 63, next-header IPIP (4) payload length: 60) 2001:db8:40c8:1200:0:c633:64c8:12 > 2001:db8:ff::1: IP (tos 0x0, ttl 63, id 29008, offset 0, flags [DF], proto TCP (6), length 60)
    198.51.100.200.4388 > 203.0.113.1.80: Flags [S], cksum 0xe909 (correct), seq 370456651, win 64800, options [mss 1200,sackOK,TS val 2945805426 ecr 0,nop,wscale 7], length 0
```

IPv6 from the home does not take this path. H1 reaches 2001:db8:f00::1 with its own address, 2001:db8:40c8:1201::10, and the web server
sees that address.

## 3. Configuration and output

### 3.1 The home router

Six parts of CE1's configuration act on a packet from the home, in this order. Put the pointer on a blue number (on a phone, tap it) to
see its lines.

:::walk
legend: "A packet from H1 through CE1. Orange: written here. Blue numbers: the configuration lines."
rows:
  - {wire: "[[IPv4 192.168.1.10 → 203.0.113.1]] [[TCP 48050 → 80]] _from H1"}
  - panel: CE1
    sub: home router (CE)
    items:
      - ref: 1
        head: "**Translate on these interfaces** `nat64 enable`"
        say: ["On the home side and on the WAN side"]
      - ref: 2
        head: "**Send IPv4 to MAP-E** `nat64 route 0.0.0.0/0 …`"
        say: ["The default route points to NVI0, where the wrapping happens"]
      - ref: 3
        head: "**NAT44** `ip nat inside source list HOME pool MAPE overload`"
        say: ["The pool holds only the shared address"]
      - ref: 4
        head: "**Pick a port of your set** `port-set-id 18`"
        say: ["With the port parameters of the rule: 4388"]
      - ref: 5
        head: "**Wrap** `basic-mapping-rule`, `border-relay-address`"
        say: ["Source: the MAP address. Destination: the border relay"]
      - ref: 6
        head: "**Own the MAP address** `ipv6 address … :0:c633:64c8:12/64`"
        say: ["Without it, the way back ends at CE1's door"]
  - {wire: ["[[!IPv6 2001:db8:40c8:1200:0:c633:64c8:12]] _source", "[[!→ 2001:db8:ff::1]] _to BR1"]}
:::

:::config CE1 — MAP-E for home 1 (PSID 18)
interface GigabitEthernet1                                  ## The WAN side (IPv6 only)
 ipv6 address 2001:db8:40c8:1200:0:c633:64c8:12/64          ## ⑥ The MAP address, next to the provider's ::2
 nat64 enable                                               ## ① Translate on this interface
interface GigabitEthernet2                                  ## The home side
 nat64 enable                                               ## ① The same here
ip access-list standard HOME                                ## Which inside addresses get NAT44
 permit 192.168.1.0 0.0.0.255
ip nat pool MAPE 198.51.100.200 198.51.100.200 netmask 255.255.255.0   ## ③ One address: the shared one
ip nat inside source list HOME pool MAPE overload           ## ③ NAT44 with ports
nat64 settings map-e ce                                     ## This box is a customer edge
nat64 map-e domain 1                                        ## The domain
 border-relay-address 2001:db8:ff::1                        ## ⑤ Where the tunnel goes
 basic-mapping-rule                                         ## The provider's rule
  ipv6-prefix 2001:db8:4000::/40                            ## ⑤ Rule IPv6 prefix
  ipv4-prefix 198.51.100.0/24                               ## Rule IPv4 prefix
  port-parameters share-ratio 256 port-offset-bits 4        ## ④ 8 PSID bits, offset 4
  port-set-id 18                                            ## ④ The PSID of this home
  local-ipv4-prefix 192.168.1.0/24                          ## The home network
nat64 route 0.0.0.0/0 GigabitEthernet1                      ## ② IPv4 goes to MAP-E
:::

The rule has no line for the start port or the number of ports. They follow from the share ratio and the offset, and the router shows
them:

```console
MAP-E Domain 1
   Mode MAP
   Border-relay-address
      Ip-v6-address 2001:DB8:FF::1
   Basic-mapping-rule
      Ip-v6-prefix 2001:DB8:4000::/40
      Ip-v4-prefix 198.51.100.0/24
      Local-Ip-v4-prefix 192.168.1.0/24
      Port-parameters
         Share-ratio 256   Contiguous-ports 16   Start-port 4096
         Share-ratio-bits 8   Contiguous-ports-bits 4   Port-offset-bits 4
      Port-set-id 18
```

The NAT table shows the ports at work. Each new connection takes the next port of the set, starting at 4384:

```console
tcp  198.51.100.200:4388   192.168.1.10:48050    203.0.113.1:80        203.0.113.1:80
tcp  198.51.100.200:4384   192.168.1.10:53242    203.0.113.1:80        203.0.113.1:80
tcp  198.51.100.200:4385   192.168.1.10:52874    203.0.113.1:80        203.0.113.1:80
```

#### How a real home router differs

On this board, everything is written into CE1's configuration by hand. In a real home, the user writes none of it: the home router receives the
values from the network, or calculates them from what it receives.

| CE1's configuration | In a real home |
|---|---|
| The WAN's IPv6 address and the delegated /56 | Received from the access network automatically (DHCPv6 prefix delegation or RA) |
| The rule (`basic-mapping-rule`) and `border-relay-address` | Received in DHCPv6 options (RFC 7598). With v6プラス, the router fetches it from a rule server |
| Its own IPv4 address (198.51.100.200 in the pool), `port-set-id 18`, and the MAP address | Not handed out at all. The router applies the rule to the prefix it received and calculates them (the arithmetic of sections 2.1 and 2.2) |

This board is a lab for learning by configuring the CE, and it has neither a DHCPv6 server nor a rule server. In exchange, what a CE needs in
order to work shows up one configuration line at a time.

That the third row is never handed out is the design of MAP itself ([Sharing addresses, section 1.3](h4-m16-map-t.html#s1-3)). The provider
already hands every home an IPv6 prefix, so writing the home's number into it does away with a separate way to hand out IPv4 and with a ledger
of who got what. The rule is the same for every home, so it can be handed out from one place. The only thing that differs from home to home is the prefix it received.

The rule is applied to the prefix received directly from the access network. Yamaha's document says that a router receiving a /60 by DHCPv6-PD
from behind a home gateway cannot have the rule applied.

### 3.2 Packets that grow by 40 bytes

Wrapping adds an IPv6 header of 40 bytes. On this board, downloads from SRV to H1 go through at full size, and uploads from H1 to SRV
stop after the first few packets.

The two directions are built by different boxes. The BR builds the downloads and its pieces reach CE1. CE1 builds the uploads: by default
it adds a Fragment Header and splits a wrapped packet that is too large, and BR1 does not take the pieces. On the access link they look like
this:

```console
15:25:33.995118 IP6 (hlim 62, next-header Fragment (44) payload length: 1232) 2001:db8:40c8:1200:0:c633:64c8:12 > 2001:db8:ff::1: frag (0x00007153:0|1224) IP truncated-ip - 16 bytes missing! (tos 0x0, ttl 63, id 29011, offset 0, flags [DF], proto TCP (6), length 1240)
15:25:33.995159 IP6 (hlim 62, next-header Fragment (44) payload length: 24) 2001:db8:40c8:1200:0:c633:64c8:12 > 2001:db8:ff::1: frag (0x00007153:1224|16)
```

`nat64 settings fragmentation header disable`, which is in the guide's example, changes CE1's reply. It drops the packet and tells
H1 with ICMP how large a packet may be. H1 remembers it, and the upload goes through:

```console
15:27:59.414373 IP 192.168.1.1 > 192.168.1.10: ICMP 203.0.113.1 unreachable - need to frag (mtu 1240), length 36
```

```console
203.0.113.1 via 192.168.1.1 dev ens3 src 192.168.1.10 uid 1000
    cache expires 599sec mtu 1240
```

1240 + 40 = 1280, the smallest MTU that IPv6 allows. This customer edge builds nothing larger. A home router in service sets its own
tunnel MTU; Yamaha's example for v6プラス uses 1460. Lowering the TCP MSS on the home side also gets TCP through, but only TCP.

`show nat64 settings` words the setting the other way round: with `disable` configured, the line reads `fragmentation header: TRUE`.
Read it as "the disable is on".

### 3.3 Coming in from outside

A connection from the internet to the shared address can only use one of your ports, and it needs a static NAT entry in the home router.
On this board, CE1 accepted `ip nat inside source static tcp 192.168.1.10 22 198.51.100.200 8480` (8480 is in the set of PSID 18), and
BR1 wrapped the connection toward CE1. CE1 then dropped it: `show ip nat statistics` counted `Out-to-in drops`, and the platform
counted `NatOut2in`, also with `ip nat inside` and `ip nat outside` on the interfaces.

Yamaha's notes for v6プラス say that reaching a server in the home from the WAN side is difficult. Coming in over IPv6 does not have this
problem, since every home device has its own address.

## 4. Pitfalls

- **The MAP address is not on the WAN**: the packets leave, and nothing comes back. BR1 wraps the answers to the MAP address, which no
  device on the link owns.
- **`prefix-length 32` in the NAT pool**: rejected with `% Invalid input`. A pool of one address takes `netmask`.
- **`start-port` together with `port-offset-bits`**: rejected. Give the share ratio and the offset; the start port follows.
- **Ping from CE1 itself**: fails with the default source, because CE1 has no IPv4 address on the WAN side and the guide does not support
  packets that the CE generates. `ping … source GigabitEthernet2` goes through.
- **Uploads stop, downloads work**: see section 3.2.

Do Task M16E-1, M16E-2 and M16E-3. CE1 starts with IPv6 only: the WAN address ::2, the home network, and a default route to BR1.

<p class="tolab"><a href="/_learn?id=XRT-20&amp;step=m16e1">Open Task M16E-1 in the workspace</a> — <a href="h9b-m16-mape-practice.html">The tasks</a></p>

:::note
The outputs come from lab XRT-20: Catalyst 8000V 17.15.1a as CE1 and BR1 (license level network-advantage with dna-advantage), and
Ubuntu 24.04 as H1, CE2 and SRV. The connection of section 2.3 was captured with the MSS of the home side set to 1200 while section 3.2 was
being measured; the MSS does not change the path. The ports chosen by NAT44 are those of one run. CE2 is a Linux customer edge (an ip6tnl
tunnel and NAPT44 with the ports 4400 to 4415) standing in for the neighbor.
BR1 plays the border relay with `nat64 settings map-e br`. IOS XE documents MAP-E only for the customer edge, and on a test board this
border relay did not check the source port of a wrapped packet, which RFC 7597 section 8.1 requires. It stands here only for the provider's side. The IOS XE command reference has
`nat64 provisioning mode jp01`, which fetches the rule from a server for Japan; it was not tried on this board.
Sources: RFC 7597 (MAP-E; sections 5, 6 and 8.1), RFC 7598 (DHCPv6 options for MAP), Cisco IP Addressing Configuration Guide, Cisco IOS XE 17.x, "Mapping of Address and Port
Using Encapsulation" (restrictions, port parameters, the configuration example), Yamaha "v6プラス対応機能" (technical documents of the RT
series, $Date 2026/11/17: the rule is fetched from a server, the tunnel MTU 1460, the port limits, reaching a home server from the WAN, a /60 behind a home gateway),
Cisco Catalyst SD-WAN Qualified Command Reference, "NAT Commands" (`nat64 provisioning mode jp01`). Read in December 2026.
:::
