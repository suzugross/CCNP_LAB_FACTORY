# M16 — Running out of addresses: NAT444 and CGN

This page is about a provider that has fewer public IPv4 addresses than subscribers. The answer is a second NAT, run by the
provider for its subscribers: carrier grade NAT (CGN). Together with the NAT in the home router there are two stages of
IPv4-to-IPv4 translation, and the arrangement is called NAT444.

It is part of 2.7 of the blueprint, and Task M16-1 of lab XRT-19 uses it. Ways of sharing addresses that need no table of
flows (MAP-T, MAP-E) or no NAT at the customer (DS-Lite) are on
[Sharing addresses](h4-m16-map-t.html); reaching IPv4 from an IPv6-only side is on
[NAT64 and DNS64](h2-m16-nat64.html).

## 1. What it is good for

### 1.1 The problem: one /28 for a whole segment

On access segment A, two subscriber routers hang off the switch SW1. CPE1 has a home behind it, with H1 at 192.168.1.10.
CPE2 is a subscriber router that does no translation at all. CGN1, the provider's exit from the segment, reaches the
upstream X1 through PE1. The server addresses 203.0.113.1 and 203.0.113.129 are on X1.

:::topo
nodes:
  H1: {at: [0, 0], kind: host, label: "H1 192.168.1.10"}
  CPE1: {at: [2.1, 0], label: "CPE1"}
  CPE2: {at: [2.1, 1.2], label: "CPE2"}
  SW1: {at: [3.9, 0.6], label: "SW1"}
  CGN1: {at: [5.7, 0.6], label: "CGN1"}
  PE1: {at: [7.7, 0.6], label: "PE1"}
  X1: {at: [9.5, 0.6], label: "X1 (203.0.113.1)"}
links:
  - {a: H1, b: CPE1, lb: ".1", tb: 0.8}
  - {a: CPE1, b: SW1, la: "100.64.0.11", ta: 0.35}
  - {a: CPE2, b: SW1, la: "100.64.0.12", ta: 0.35}
  - {a: SW1, b: CGN1, lb: "Gi1 .1", tb: 0.7}
  - {a: CGN1, b: PE1, la: "Gi2 10.0.12.2", lb: ".1", ta: 0.36, tb: 0.86}
  - {a: PE1, b: X1, label: "eBGP"}
frames:
  - {label: "ACCESS-A 100.64.0.0/24", nodes: [CPE1, CPE2, SW1]}
:::

The provider has 198.51.100.0/28 to give to this segment: 198.51.100.1 to 198.51.100.14. That is fourteen addresses. A
real segment may have thousands of subscribers; this one has two, and one of them has a home behind it.

### 1.2 What came before: an address for everyone, then NAT at the customer

- **A public address for every subscriber.** Each subscriber router gets one address of the pool, and nothing is
  translated. Simple, and it works for exactly fourteen subscribers.
- **NAT at the customer.** CPE1 translates its whole home to one address of its own. The home then needs one address
  instead of one per device. Fourteen homes instead of fourteen devices is better, and still fourteen.
- **Private addresses between the subscriber and the provider.** CPE1 is then given an address from a range that is not
  routed on the internet, and it costs nothing. On this board it is 100.64.0.11. Nobody on the internet can send anything
  back to it.

Before CGN1 translates anything, the third one is all there is. The ping leaves, and the answer has nowhere to go:

```console
H1#ping 203.0.113.1 repeat 2
Type escape sequence to abort.
Sending 2, 100-byte ICMP Echos to 203.0.113.1, timeout is 2 seconds:
..
Success rate is 0 percent (0/2)
```

The packets carry the source 100.64.0.11, and X1's BGP table has no route for any part of 100.64.0.0/10. The request is not
at fault. It only asked to be answered at an address that X1 has never heard of.

### 1.3 The answer: one more NAT, in the provider

The provider adds a second NAT, on CGN1. It puts many subscribers behind a few public addresses and tells them apart by
the port, as the home router does with the devices in the home. The path from H1 to X1 then has three IPv4 address
spaces, hence the three 4s:

| Address space | Where | On this board |
|---|---|---|
| Private (RFC 1918) | In the home, behind CPE1 | 192.168.1.0/24 |
| Shared address space (RFC 6598) | Between the CPE and CGN1 | 100.64.0.0/24, out of 100.64.0.0/10 |
| Public | Beyond CGN1 | 198.51.100.1 to .14 |

The name says which translations exist: NAT44 is one translation between IPv4 addresses, NAT444 is two of them. CGN is the
provider's half, usually on a device that serves a very large number of subscribers, and RFC 6888 is the list of
requirements for it.

## 2. How it works

### 2.1 Two stages, packet by packet

Follow one ping from H1 to 203.0.113.1. The numbers after the colon are the ICMP identifier; for TCP and UDP it would be the
port, and a NAT treats the two in the same way (RFC 6888 calls the identifier the equivalent of a port). Neither stage
changes the destination.

:::walk
legend: "Each packet shows source and destination. Orange: rewritten by the device the packet just left. The number after the colon is the ICMP identifier."
rows:
  - {node: H1, kind: host, say: ["~ping 203.0.113.1", "~source 192.168.1.10, ICMP identifier 1"]}
  - {wire: "[[IP 192.168.1.10:1 → 203.0.113.1]] _HOME-1"}
  - panel: CPE1
    sub: first stage (the home NAT)
    items:
      - say: ["**Table of CPE1**: `192.168.1.10:1` ↔ `100.64.0.11:1025`", "~1 was replaced with 1025, and the address with the one of CPE1"]
  - {wire: "[[!IP 100.64.0.11:1025 → 203.0.113.1]] _ACCESS-A, shared address space"}
  - panel: CGN1
    sub: second stage (the CGN)
    items:
      - say: ["**Table of CGN1**: `100.64.0.11:1025` ↔ `198.51.100.1:1025`", "~the identifier stays 1025; the destination is in no column"]
  - {wire: "[[!IP 198.51.100.1:1025 → 203.0.113.1]] _to PE1 and X1"}
  - {node: X1, say: ["Answers to 198.51.100.1", "~It sees neither of the other two addresses here"]}
  - {wire: "[[IP 203.0.113.1 → 198.51.100.1:1025]] _the answer, to PE1"}
  - {node: PE1, say: ["~198.51.100.0/28 is behind CGN1 (section 3.3)"]}
  - {wire: "[[IP 203.0.113.1 → 198.51.100.1:1025]] _to CGN1"}
  - panel: CGN1
    sub: second stage, read backwards
    items:
      - say: ["**Table of CGN1**: `198.51.100.1:1025` → `100.64.0.11:1025`"]
  - {wire: "[[!IP 203.0.113.1 → 100.64.0.11:1025]] _ACCESS-A"}
  - panel: CPE1
    sub: first stage, read backwards
    items:
      - say: ["**Table of CPE1**: `100.64.0.11:1025` → `192.168.1.10:1`"]
  - {wire: "[[!IP 203.0.113.1 → 192.168.1.10:1]] _HOME-1"}
  - {node: H1, kind: host, say: ["~gets its answer"]}
  - aside: "CPE2 also sends a ping"
    say: ["[[IP 100.64.0.12:0 → 203.0.113.1]] _no first stage", "[[!IP 198.51.100.1:1024 → 203.0.113.1]] _same public address, another identifier"]
  - aside: "Without CGN1's stage"
    say: ["~X1 would be asked to answer 100.64.0.11 (section 1.2)"]
:::

The two tables hold one line each for this flow. On CPE1, one line per flow of the home, with the home's own addresses on
the inside:

```console
CPE1#show ip nat translations
Pro Inside global         Inside local          Outside local         Outside global
icmp 100.64.0.11:1025     192.168.1.10:1        203.0.113.1:1         203.0.113.1:1025
```

On CGN1, one line per flow of the segment, with the addresses of the subscriber routers on the inside:

```console
CGN1#show ip nat translations
Pro  Inside global         Inside local          Outside local         Outside global
tcp  198.51.100.1:12803    100.64.0.12:12803     ---                   ---
icmp 198.51.100.1:1024     100.64.0.12:0         ---                   ---
icmp 198.51.100.1:1025     100.64.0.11:1025      ---                   ---
Total number of translations: 3
```

CGN1 does not know that a home exists behind 100.64.0.11, and CPE1 does not know that there is another NAT after it. Each
sees one side of one translation, and the two of them are enough.

### 2.2 What the CGN mode changes: nothing about the destination is kept

Look at the last two columns of CGN1's translation table: `---`. In the usual NAT they would hold the destination, one line per
destination (section 3.2 has the same table without the CGN mode). In the CGN mode, CGN1 writes down only the inside half of
a flow: which inside address and port, and which outside address and port.

That is possible because of **EIM** (endpoint-independent mapping), which RFC 4787 (for UDP) and RFC 5382 (for TCP) require and
RFC 6888 makes every CGN follow: the outside address and port given to an inside address and port stay the same whichever
destination is contacted. CPE2's 100.64.0.12:12803 would be 198.51.100.1:12803 to every server in the world, so one line
would be enough for all of them.

The gain is size. A client that talks to a hundred servers from one port needs one line instead of a hundred, and the IOS XE
guide gives exactly this as the reason CGN scales: the destination is not stored. Where the packets are going is none of
the NAT's business; it only translates the source.

The other half of the same idea is about the way in. **EIF** (endpoint-independent filtering) lets a packet from any outside
address through to a mapping that exists, whoever it was opened towards. RFC 6888 recommends it for a CGN, because some
games and peer-to-peer applications rely on it, and the IOS XE guide lists both as supported. Setting the mode also turns
off the mappings of outside addresses (section 3.2).

### 2.3 PAP and BPA

A pool has more than one address, so a NAT has to decide which one to give. A NAT that picks at random can give one
subscriber two outside addresses at the same time. RFC 4787 warns about the result: applications that use several ports from
one endpoint but negotiate an address only once, such as some that carry RTP and RTCP, find the second session arriving
from a stranger.

**PAP** (Paired Address Pooling) keeps every flow of an inside address on the same outside address, whatever the protocol.
RFC 6888 makes it the required default of a CGN. On IOS XE it is a separate setting, `ip nat settings pap`, and it
applies to PAT only, the case in which addresses are shared at all.

PAP on IOS XE fills up one address before using the next. By default up to 120 inside addresses share one outside address,
so a pool of 14 addresses serves 14 × 120 = 1,680 subscribers. The pairing lasts as long as the subscriber has a session;
after that, it may get another address the next time. On this board, with two subscribers, both fit on the first
address, and the statistics show 1 of 14 in use (section 3.2).

Ports are the other half of what is being shared. **BPA** (Bulk Port Allocation) gives a subscriber a set of ports at once
instead of one port per flow. The pairing with one outside address does not change. The ports come in sets, and the record
is per set (section 4.2): one line for the set instead of one for every session. RFC 6888 names the three aims
of a way to hand out ports: use as many as possible, keep the log small, and make the ports hard to guess. It adds that
satisfying one costs another. It does not say which one wins.

### 2.4 The addresses toward the CPE: why 100.64.0.0/10 must not leave

The range between a CPE and a CGN must not be routed on the internet, and the homes must not be using it already.
Homes use RFC 1918 addresses, chosen by the customer, and a provider cannot know which ones; with a private address on both
sides of a CPE, a home with the same block would meet itself. RFC 6598 sets aside 100.64.0.0/10 for that place, the
**shared address space**.

It is called shared because every provider uses the same addresses. So:

- a route for any part of it must not be passed to another provider,
- packets from or to such an address must not cross the border, and a provider must drop them on its links from others
  (RFC 6598, sections 4 and 6). The exception is a business relationship such as a CGN that one provider hosts for another.

On this board the segment is in neither CGN1's BGP nor its IS-IS, which runs on the core link and the loopback only. X1
learns nothing about it:

```console
X1#show ip bgp | include 100.64
X1#
```

What is advertised is the pool, and only the pool. The addresses of the subscribers stay on the segment.

## 3. Configuration and output

### 3.1 Configuration on CGN1

The first stage is already there. CPE1 hides its home behind its WAN interface. This is NAT as in any home router: a list of
who is translated, and an interface whose address is used, with `overload` so that everyone shares it.

:::config CPE1 — the first stage, already in place
interface Ethernet0/0                         ## the WAN side (ACCESS-A)
 ip address 100.64.0.11 255.255.255.0
 ip nat outside                               ## translated traffic leaves here
!
interface Ethernet0/1                         ## the home side
 ip address 192.168.1.1 255.255.255.0
 ip nat inside                                ## translated traffic comes in here
!
ip access-list standard HOME-LAN              ## who is translated
 permit 192.168.1.0 0.0.0.255
ip nat inside source list HOME-LAN interface Ethernet0/0 overload   ## to the address of Ethernet0/0, sharing it by port
:::

The second stage has the same shape with more parts. Five blocks, in this order:

:::config CGN1 — the shape of the second stage
ip nat settings mode cgn                                    ## ① the two NAT modes, before everything else
ip nat settings pap                                         ## ① one subscriber stays on one address
!
ip nat pool <name> <first> <last> prefix-length <n>         ## ② the public addresses
!
ip access-list standard <name>                              ## ③ who is translated
 permit <subscriber addresses>
ip nat inside source list <list> pool <pool> overload       ## ③ the rule: who, to which pool, by port
!
interface <the subscriber side>
 ip nat inside                                              ## ④ inside
interface <the core side>
 ip nat outside                                             ## ④ outside
!
ip route <the pool> <mask> Null0                            ## ⑤ the pool, as a route
router bgp <as>
 address-family ipv4
  network <the pool> mask <mask>                            ## ⑤ and to PE1
:::

The figure follows a packet through these blocks, out and back. Put the pointer on a number (tap on a phone) and the
part of the configuration appears.

:::walk
legend: "A packet of CPE1 through the blocks of CGN1, and the answer back. Orange: rewritten. Blue numbers: the blocks."
rows:
  - {node: CPE1, say: ["~the first stage is done (section 2.1)"]}
  - {wire: "[[IP 100.64.0.11:1025 → 203.0.113.1]] _into GigabitEthernet1"}
  - panel: CGN1
    sub: on the way out
    items:
      - ref: 4
        head: "**Inside** `ip nat inside` on GigabitEthernet1"
        say: ["The packet came in on an inside interface, so a rule is looked for"]
      - ref: 3
        head: "**The rule** `ip nat inside source list SUBSCRIBERS pool CGN-POOL overload`"
        match:
          - ["permit 100.64.0.0 0.63.255.255", true, "hit → translate the source"]
      - ref: 1
        head: "**The modes** `ip nat settings mode cgn` and `ip nat settings pap`"
        say: ["cgn: the entry keeps no destination", "pap: same inside address, same outside address"]
      - ref: 2
        head: "**The pool** `ip nat pool CGN-POOL 198.51.100.1 198.51.100.14 prefix-length 28`"
        say: ["Outside address 198.51.100.1, and the identifier 1025"]
      - ref: 4
        head: "**Outside** `ip nat outside` on GigabitEthernet2"
        say: ["The source is rewritten on the way out of here"]
  - {wire: "[[!IP 198.51.100.1:1025 → 203.0.113.1]] _out of GigabitEthernet2, to PE1 and X1"}
  - {node: PE1, say: ["~has an IPv4 route for 198.51.100.0/28, learned from CGN1", "~X1 has the /24 that PE1 advertises"]}
  - {wire: "[[IP 203.0.113.1 → 198.51.100.1:1025]] _X1's answer, back to CGN1"}
  - panel: CGN1
    sub: the answer
    items:
      - ref: 5
        head: "**Being reachable** `network 198.51.100.0 mask 255.255.255.240`"
        say: ["PE1 was told by BGP that the pool is here, so the answer comes back to CGN1"]
      - say: ["~The entry is read backwards: 198.51.100.1:1025 → 100.64.0.11:1025"]
  - {wire: "[[!IP 203.0.113.1 → 100.64.0.11:1025]] _out of GigabitEthernet1, to CPE1"}
  - aside: "Without ⑤"
    say: ["~The answer reaches PE1, because PE1 advertises the /24. PE1 has no route to 198.51.100.1 that is longer than its own /24"]
  - aside: "Without ①"
    say: ["~The NAT works as usual: the table keeps the destination of every flow (section 3.2)"]
:::

:::config CGN1 — the second stage of NAT444 for the subscribers of segment A
ip nat settings mode cgn                                      ## ① the table keeps the inside half of a flow only
ip nat settings pap                                           ## ① every flow of one inside address leaves on one outside address
!
ip nat pool CGN-POOL 198.51.100.1 198.51.100.14 prefix-length 28   ## ② the public addresses, 14 of them
!
ip access-list standard SUBSCRIBERS                           ## ③ who is translated
 permit 100.64.0.0 0.63.255.255                               ## ③ 100.64.0.0/10, the whole shared address space
ip nat inside source list SUBSCRIBERS pool CGN-POOL overload  ## ③ translate them to the pool, sharing by port
!
interface GigabitEthernet1                                    ## ④ the access segment
 ip nat inside                                                ## ④ subscribers come in here
!
interface GigabitEthernet2                                    ## ④ the core side
 ip nat outside                                               ## ④ translated traffic leaves here
!
ip route 198.51.100.0 255.255.255.240 Null0                   ## ⑤ a route for the pool, because no interface has it
router bgp 65000
 address-family ipv4
  network 198.51.100.0 mask 255.255.255.240                   ## ⑤ advertise that route to PE1
:::

Put block ① first. The IOS XE guide says that mode changes are not allowed on an active NAT device, and before the rule exists
there is nothing to translate.

### 3.2 Reading the output

**`show ip nat translations`.** A few pings in the two modes of the NAT. This is the default mode:

```console
CGN1#show ip nat translations
Pro  Inside global         Inside local          Outside local         Outside global
icmp 198.51.100.1:1024     100.64.0.11:1024      203.0.113.1:1024      203.0.113.1:1024
icmp 198.51.100.1:2        100.64.0.12:2         203.0.113.1:2         203.0.113.1:2
icmp 198.51.100.1:3        100.64.0.12:3         203.0.113.1:3         203.0.113.1:3
Total number of translations: 3
```

And this is the CGN mode, with a telnet of CPE2 open at the same time:

```console
CGN1#show ip nat translations
Pro  Inside global         Inside local          Outside local         Outside global
tcp  198.51.100.1:11779    100.64.0.12:11779     ---                   ---
icmp 198.51.100.1:76       100.64.0.12:76        ---                   ---
icmp 198.51.100.1:1024     100.64.0.11:1024      ---                   ---
Total number of translations: 3
```

- `Inside global`: the outside address and port (or identifier) that the world sees.
- `Inside local`: the subscriber. 100.64.0.11 is CPE1, never H1. H1 is on the far side of a table that CGN1 does not have.
- `Outside local`, `Outside global`: the destination as seen from either side. In the CGN mode they are `---`.

**`show ip nat statistics`** (excerpt) has the counts, and the pool:

```console
CGN1#show ip nat statistics
Total active translations: 3 (0 static, 3 dynamic; 3 extended)
Outside interfaces:
  GigabitEthernet2
Inside interfaces: 
  GigabitEthernet1
Hits: 1348  Misses: 158
...
Expired translations: 148
Dynamic mappings:
-- Inside Source
[Id: 2] access-list SUBSCRIBERS pool CGN-POOL refcount 3
 pool CGN-POOL: id 2, netmask 255.255.255.240
	start 198.51.100.1 end 198.51.100.14
	type generic, total addresses 14, allocated 1 (7%), misses 0
...
```

- `Hits` and `Misses`: lookups that found an entry, and lookups that did not and had to try to make one.
- `refcount 3`: three translations belong to this rule, which is the number of lines in the table.
- `total addresses 14, allocated 1 (7%)`: one of the fourteen addresses of the pool is in use. Two subscribers fit on it.
- The second `misses`, on the pool, counts failures to get an address from the pool. It is 0.

**The running configuration** has one line that nobody typed:

```console
CGN1#show running-config | include ip nat|198.51
 ip nat inside
 ip nat outside
  network 198.51.100.0 mask 255.255.255.240
ip route 198.51.100.0 255.255.255.240 Null0
ip nat settings mode cgn
no ip nat settings support mapping outside
ip nat settings pap 
ip nat pool CGN-POOL 198.51.100.1 198.51.100.14 prefix-length 28
ip nat inside source list SUBSCRIBERS pool CGN-POOL overload
```

`no ip nat settings support mapping outside` came with `ip nat settings mode cgn`. The IOS XE guide says that NAT outside
mappings are disabled automatically in the CGN mode.

| What to look at | What it tells |
|---|---|
| `show running-config \| include ip nat` | Both modes, the pool, the rule, and that inside and outside are set (not on which interfaces) |
| `show ip nat translations` on CGN1 | Who uses which outside address and port now; `---` in the last two columns |
| `show ip nat statistics` on CGN1 | How many translations, and how many addresses of the pool are in use |
| `show ip nat translations` on CPE1 | The first stage: the home's address behind the subscriber's |
| `show bgp ipv4 unicast 198.51.100.0/28` on PE1 | Whether the pool is known upstream of CGN1 |

### 3.3 The way back: why the pool is advertised

The outside address is not on any interface of CGN1. Nothing on the network has reason to send an answer there unless
somebody says so. CGN1 says it in iBGP, and that needs something to say: `network` advertises a prefix only if the
routing table has exactly that prefix. The static route to Null0 is there to be that entry.

PE1 takes the /28 into its own table, and does not pass it to the upstreams. It advertises one aggregate, 198.51.100.0/24,
which covers the pools of CGN1 and of XLAT1. So there are two questions, and they are answered in two places.

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 198.51.100.0/28
...
Paths: (1 available, best #1)
Advertisements of this net are suppressed by an aggregate.
  Not advertised to any peer
...
  Local
    10.255.0.2 (metric 10) from 10.255.0.2 (10.255.0.2)
      Origin IGP, metric 0, localpref 100, valid, internal, best, group-best
      Received Path ID 0, Local Path ID 1, version 23
X1#show ip bgp 198.51.100.0
BGP routing table entry for 198.51.100.0/24, version 9
Paths: (2 available, best #1, table default)
...
  65000, (aggregated by 65000 10.255.0.1)
    10.0.101.1 from 10.0.101.1 (10.255.0.1)
      Origin IGP, localpref 100, valid, external, atomic-aggregate, best
...
```

- PE1 answers "where is 198.51.100.1?": behind 10.255.0.2, that is CGN1.
- X1 answers "who takes traffic for 198.51.100.x?": AS 65000.

The second one was true before the pool was advertised. XLAT1 already advertises 198.51.100.32/27, which is enough to make the
aggregate exist, so X1 has the /24 from the start. Seen from X1, a pool that nobody advertises looks like a pool that
somebody does. The question about the pool has to be asked on PE1.

## 4. Records and traceability

### 4.1 What the far side sees

Two telnets to X1 are open at the same time: one from H1, behind CPE1 and CGN1, and one from CPE2, behind CGN1 only.
X1 shows them with one address (excerpt):

```console
X1#show users
    Line       User       Host(s)              Idle       Location
   2 vty 0                idle                 00:00:16 198.51.100.1
   3 vty 1                idle                 00:00:16 198.51.100.1
...
X1#show tcp brief all
TCB       Local Address               Foreign Address             (state)
...
727F2EBEAFC0  203.0.113.1.23             198.51.100.1.38402          ESTAB
...
727F2D483450  203.0.113.1.23             198.51.100.1.4096           ESTAB
...
```

The two sessions differ only in the port after the address. And that port is the only thing that leads back to a
subscriber, through the table that only CGN1 has. Here is the table of CGN1 then (excerpt, in the default mode, so the last two
columns are filled in):

```console
CGN1#show ip nat translations
Pro  Inside global         Inside local          Outside local         Outside global
tcp  198.51.100.1:4096     100.64.0.11:4096      203.0.113.1:23        203.0.113.1:23
tcp  198.51.100.1:38402    100.64.0.12:38402     203.0.113.1:23        203.0.113.1:23
...
```

198.51.100.1:4096 is CPE1, and 198.51.100.1:38402 is CPE2. Ask about 198.51.100.1 without a port, and the answer is "one of
everybody on it".

### 4.2 Why the provider keeps NAT logs

A complaint arrives months later: an address, a port, a time. The table of CGN1 is of no use then. Entries expire, and the
same address and port go to somebody else. So, to be able to answer, the provider has to record the mapping when it is created.
RFC 6888 suggests what each record holds (as information, not as a requirement):

- the transport protocol,
- the subscriber (the inside source address, for a plain NAT),
- the external source address,
- the external source port,
- the time.

Whoever complains has to state the external address, the port, the time and the protocol. Without the port, the record
cannot pick one subscriber out of everyone behind the address. Without the time, it cannot pick one of those who had the
port one after the other. The destination is not on the list, and RFC 6888 advises against logging it unless there is a reason, for the privacy of the
subscribers. The CGN mode keeps no destination in the table, and the IOS XE guide says that its log leaves it out by default
as well.

A log line per session is where the size goes wrong: one line when a session starts and one when it ends, for every
subscriber. The BPA of section 2.3 cuts it: the log is written when a set of ports is allocated to a subscriber and when
it is freed, however many sessions run inside it. The record then says "this subscriber had these ports from this time to
that time", which answers the complaint with less detail and far less paper.

- On IOS XE, BPA requires both the CGN mode and PAP, and its messages are exported as NetFlow v9, not as syslog.
- The second stage is the provider's. The address of H1 is in CPE1's table and nowhere else. The log identifies a
  subscriber; what happens inside the home is the subscriber's own record-keeping.

### 4.3 Limits of the platform, and of this board

The IOS XE guide lists what the CGN mode does not do. NAT outside mappings are off, and the keyword `match-in-vrf` of the
intra-VPN rules is not supported. PAP, in either mode, works with PAT only. The guide also says that CGN is not supported on
ISR 4000 routers; it says nothing about the Catalyst 8000V, which accepts both settings on this board.

On IOS XR, the ASR 9000 guide puts NAT44, NAT64 and DS-Lite on a service module (VSM). On this virtual XR, `service cgn` and
`service cgv6` are rejected as invalid input. CGN1 is therefore an IOS XE router. The Catalyst 8000V runs the network-advantage and dna-advantage license levels.

### 4.4 Pitfalls

- **The pool is not advertised.** The ping goes out translated, and the answer has no way past PE1. X1 looks fine (it has the
  aggregate either way). Look at `show bgp ipv4 unicast 198.51.100.0/28` on PE1.
- **The first ping can lose packets.** Repeat the test before looking for a fault.
- **The ICMP identifier is treated like a port.** Without BPA, CGN1 does not give one identifier of an outside address to two
  subscribers. In the table below (excerpt), CPE2 holds 198.51.100.1:1024, and a ping of CPE1 with identifier 1024 leaves as
  2. The ping works; the numbers in the table are not always the ones that were sent.
- **The wildcard of the shared space.** `0.63.255.255` is the wildcard of a /10. `0.255.255.255` would match all of
  100.0.0.0/8, including addresses that belong to others.

```console
CGN1#show ip nat translations
Pro  Inside global         Inside local          Outside local         Outside global
icmp 198.51.100.1:2        100.64.0.11:1024      ---                   ---
icmp 198.51.100.1:1024     100.64.0.12:0         ---                   ---
icmp 198.51.100.1:1025     100.64.0.11:1025      ---                   ---
...
```

## 5. How this compares with other ways of sharing

NAT444 is the way that needs nothing from the subscriber's equipment: the CPE does what it has always done, and all the state
in the provider's network is on CGN1. The price is that state: a table of flows on a provider's device, and the records. Other methods move it
elsewhere.

| Method | How addresses are shared | Where the state is |
|---|---|---|
| NAT444 (CGN) | Two stages of NAT44, shared address space in between | A table of flows on the CGN |
| DS-Lite | IPv4 inside IPv6 to the provider, one NAT44 there | A table of flows on the provider's device, per IPv6 address of the subscriber |
| MAP-T, MAP-E | A fixed set of ports per subscriber | A NAT44 table in each CE; none at the provider. The address and port say which subscriber it is |

The page [Sharing addresses](h4-m16-map-t.html) takes the last two rows and calculates the ports by hand.

Take Task M16-1 in lab **XRT-19**. In the initial state, CGN1 has IS-IS and iBGP, and no NAT.

<p class="tolab"><a href="/_learn?id=XRT-19&amp;step=m16t1">Open Task M16-1 in the workspace</a> — <a href="h1-m16-practice.html">the task</a></p>

:::note
Measured on Catalyst 8000V 17.15.1a (CGN1, with network-advantage and dna-advantage), IOL 17.15 (X1, CPE1, CPE2, H1) and IOS XRd
26.1.1 (PE1). The output of section 1.2 is from the state in which CGN1 has no NAT. The first table of section 3.2, both
outputs of section 4.1 and the table next to them are from a board with the same names, addresses and roles on the same
software, with NAT in its default mode. In the CGN mode, X1 sees the session of CPE2 with the same source address
198.51.100.1. The other outputs are from the board of the lab, taken in different runs, so the port numbers differ from one
to the next.
The assignment of ports under BPA is not described: the recorded tables could not be explained. The table in section 4.4 is
from a run without BPA. Right after the configuration, H1 lost one of three pings and CPE2 all three, and a little later both got five
out of five; in another run H1 lost one of three and CPE2 none, and in a third nothing was lost. The reason was not
investigated.
Not measured: EIF, the logs of BPA, PAP going on to a second address of the pool, and the case "Without ⑤".
Sources: RFC 1918; RFC 6598 (Shared Address Space, 2012: sections 3, 4 and 6); RFC 6888 (CGN requirements, 2013: REQ-1, 2, 4, 7,
12 to 15, and section 4); RFC 4787 (2007: sections 4.1, REQ-1 and REQ-2); RFC 5382 (2008: REQ-1); RFC 7597 and RFC 7599 (2015: NAT44 in the CE). IP Addressing Configuration Guide, Cisco IOS
XE 17.x: "Carrier Grade Network Address Translation" (EIM and EIF, no destination kept, outside mappings disabled
automatically, mode changes not allowed on an active NAT device, `match-in-vrf` unsupported, the list of restrictions, log without the
destination), "Paired-Address-Pooling Support in NAT" (PAT only, default limit 120, fill-it-up, pairing removed when no session
is active) and "Bulk Logging and Port Block Allocation" (needs CGN mode and PAP, log per set, destination not logged,
no syslog; export as NetFlow v9). Cisco IOS IP Addressing Services
Command Reference, `show ip nat statistics` (Hits, Misses, pool misses). ASR 9000 Series CGv6 Configuration Guide 26.x (CGN on
the service module), data sheets of XRv 9000 and XRd (no CGN listed). Checked in November 2026.
Comes from measurement: the two translation tables, the CGN mode's effect on the columns, the statistics, the line that
appears by itself, the two PE1/X1 outputs, the rewritten identifiers, the empty `include 100.64`, and that XRd rejects `service cgn` and `service cgv6`.
:::
