# M16 — Appendix

This appendix collects what the main pages leave out: what was tried on this equipment and what was only read, DS-Lite
packet by packet, two outputs from before the origin check, what happens when the RPKI cache goes away, the two RFCs
behind the Fragment Header of a NAT64, SLURM and ASPA in a few sentences, and the places where the documents disagree
with each other or with the device.

## 1. What was tried, and what was only read

Several parts of this unit exist on the board only as text. The table separates the two kinds of evidence. "Refused"
means that the router answered `% Invalid input detected`.

| Part | Tried | Only read |
|---|---|---|
| CGN on IOS XR virtual routers | `service cgn cgn1` and `service cgv6 cgv6-1` on IOS XRd 26.1.1: refused. IOS XRv 9000 was not tried | The ASR 9000 guide puts NAT44, NAT64 and DS-Lite on a service module (VSM), 32-bit IOS XR only. The data sheets of XRv 9000 and XRd do not mention CGN |
| BGPsec | `bgpsec` and `bgp bgpsec` under `router bgp`, on IOS XRd 26.1.1 and IOS XE 17.15 (IOL): refused. The Catalyst 8000V and other places in the configuration were not tried | RFC 8205 and its companions. No description of it was found in the Cisco documents searched |
| MAP-T customer edge | An IOS XE 17.15 (IOL) router accepted `nat64 settings map-t ce` and a domain, with a loopback for the home. The counters stayed at 0 in both directions. The reason was not investigated | The IOS XE guide, which contradicts itself (section 7) |
| DS-Lite | Nothing | RFC 6333. It was not found in the NAT part of the IOS XE guide; the ASR 9000 guide has the AFTR on the service module (VSM) |
| MAP-E, stateless NAT64, 464XLAT | Nothing | RFC 7597, RFC 7915 and RFC 6877, and the IOS XE guide for the first two |
| NAT64 with the well-known prefix, or with a static mapping; a packet that no entry matches; a NAT64 prefix that differs from DNS64's; a pool that is not advertised | Nothing | RFC 6052 and RFC 6146, and the IOS XE guide |
| Port assignment under BPA | The setting was accepted, but the ports in the tables could not be explained | The IOS XE guide |
| EIF, the logs of BPA, PAP moving on to a second address | Nothing | RFC 6888 and the IOS XE guide |
| `match rpki` on IOS XE | Nothing | The IOS XE guide |

A refusal says that this image does not take this command. It does not say that the feature is unsupported, and "not
found" says that a search ended, not that a document does not exist. Where a page has only one of the two to offer, it
says which one.

## 2. DS-Lite in more detail

[The MAP page](h4-m16-map-t.html#s2-4) has DS-Lite in one section. The RFC follows one connection through B4 and AFTR,
with the addresses of its own example: the host is 10.0.0.1 in the home, B4 is 2001:db8:0:1::1, AFTR is
2001:db8:0:2::1 and the server is 198.51.100.1, port 80. They are the RFC's examples: 198.51.100.1, which is a pool
address on this board, is a server here.

:::walk
legend: "The example of RFC 6333 (values of the RFC). Orange: rewritten by the AFTR. In a pair of lines, the upper one is the outer header."
rows:
  - {node: Host, kind: host, say: ["~Opens a TCP session to 198.51.100.1, port 80"]}
  - {wire: "[[IPv4 10.0.0.1 → 198.51.100.1]] [[TCP 10000 → 80]]"}
  - {node: B4, say: ["Puts the packet into IPv6, as it is", "~No NAT here: the RFC says the customer device should not run one"]}
  - {wire: ["[[IPv6 2001:db8:0:1::1 → 2001:db8:0:2::1]]", "[[IPv4 10.0.0.1 → 198.51.100.1]] [[TCP 10000 → 80]]"]}
  - panel: AFTR
    sub: end of the tunnel and NAT44
    items:
      - say: ["**Table**: 2001:db8:0:1::1, 10.0.0.1, TCP, 10000 ↔ 192.0.2.1, TCP, 5000", "~The IPv6 source of the tunnel is part of the entry"]
  - {wire: "[[!IPv4 192.0.2.1 → 198.51.100.1]] [[!TCP 5000 → 80]]"}
  - {node: Server, kind: host, say: ["~Answers to 192.0.2.1, port 5000"]}
  - {wire: "[[IPv4 198.51.100.1 → 192.0.2.1]] [[TCP 80 → 5000]]"}
  - panel: AFTR
    sub: the same entry, backwards
    items:
      - say: ["192.0.2.1 port 5000 → 2001:db8:0:1::1 and 10.0.0.1 port 10000", "~The entry holds the far end of the tunnel, so no tunnel has to be configured"]
  - {wire: ["[[IPv6 2001:db8:0:2::1 → 2001:db8:0:1::1]]", "[[!IPv4 198.51.100.1 → 10.0.0.1]] [[!TCP 80 → 10000]]"]}
  - {node: B4, say: ["Takes the packet out of the IPv6 header"]}
  - {wire: "[[IPv4 198.51.100.1 → 10.0.0.1]] [[TCP 80 → 10000]]"}
  - {node: Host, kind: host, say: ["~gets its answer"]}
  - aside: "A second home that also has 10.0.0.1"
    say: ["~Its entry has the IPv6 address of its own B4, so the two do not collide"]
:::

The RFC has more to say around the translation.

- **The tunnel is larger than the packet.** Encapsulation adds 40 bytes. Either the links between B4 and AFTR get an
  MTU at least 40 bytes larger, or the IPv6 packet is fragmented after the encapsulation; the IPv4 packet inside must
  not be. Reassembly at the AFTR is expensive: it must buffer and keep track of fragments for every tunnel.
- **What goes in.** When it decapsulates, the AFTR must forward only packets whose source is in the RFC 1918 ranges,
  in the reserved range 192.0.0.0/29 or otherwise authorized, and must drop the rest.
- **DNS stays outside.** B4 gets its resolver over IPv6, so it resolves names over IPv6 and should run a DNS proxy for
  its IPv4 hosts. DNS packets are not expected to go through the AFTR.
- **The AFTR is known by address.** B4 should learn it from a DHCPv6 option (RFC 6334).
- **Who it was.** The RFC says that IPv4 addresses and timestamps are no longer enough to identify a customer. The
  AFTR should be able to log the tunnel, the protocol, the addresses and ports, and the time the binding was made.

## 3. Two outputs from before the check

The [RPKI page](h6-m16-rpki.html) describes two situations in words. These are the outputs. In the first, PE1 has no
origin validation for IPv4, and X2's 203.0.113.128/25 is the best path (excerpt).

```console
RP/0/RP0/CPU0:PE1#ping 203.0.113.129 count 5
...
.....
Success rate is 0 percent (0/5)
RP/0/RP0/CPU0:PE1#show route ipv4 203.0.113.129
...
Routing entry for 203.0.113.128/25
  Known via "bgp 65000", distance 20, metric 0
  Tag 65020, type external
...
    10.0.102.2, from 10.0.102.2, BGP external
...
```

The longest match sends the ping to X2, and nothing comes back. The right route, to X1, is in the same table and
shorter.

The second is the order of the two iBGP lines on IOS XE. `announce rpki state` without `send-community extended` is
refused, and the running configuration afterwards has no line with it.

```console
XLAT1(config-router-af)#neighbor 10.255.0.1 announce rpki state
% Configure send-community extended on the same neighbor or template first
```

## 4. When the cache goes away

RFC 8210 gives the cache three numbers to tell the router, in the End of Data PDU. The countdown of the first and the
last starts when that PDU arrives.

| Timer | What it says | Range | Recommended default |
|---|---|---|---|
| Refresh | When to ask the cache again | 1 to 86,400 s | 3,600 s |
| Retry | How long to wait before repeating a failed query | 1 to 7,200 s | 600 s |
| Expire | How long the data may be used without a successful query. The router must not keep it longer | 600 to 172,800 s | 7,200 s |

The cache here starts with the recommended values.

```console
time="2026-11-30T12:53:43Z" level=info msg="StayRTR Server started (sessionID:39600, refresh:3600, retry:600, expire:7200)"
```

IOS XR shows values of its own: a refresh time, a response time and a purge time (the last one is how long the VRPs
stay after the cache has gone). `refresh-time 30` was configured, and the other two were not. The refresh time of IOS
XE is in [section 3.3 of the RPKI page](h6-m16-rpki.html#s3-3).

```console
RP/0/RP0/CPU0:PE1#show bgp rpki server 10.0.50.10
...
  Refresh  time: 30 seconds
  Response time: 30 seconds
  Purge time:     60 seconds
...
```

With the cache stopped, 192.0.2.192/26 on PE1 was still `invalid` at 40 seconds and `not-found` at 75, which agrees
with the purge time of 60 seconds. IOS XE still held all three VRPs at 110 seconds and held none at 200 seconds; the
moment in between is not known. Neither one waited for 7,200 seconds, and the RFC's limit is a limit on how long the
data may be kept, so it was not broken. The data stopped counting at two different moments, and neither router made a
speech about it.

RFC 8210 also lets a router have several caches, in an order of preference. A router that loses one should keep its
data until it has a full set from another, and must not treat data differently by source when it validates.

## 5. The IPv6 Fragment Header

[Section 3.2 of the NAT64 page](h2-m16-nat64.html#s3-2) shows packets that carry a Fragment Header although they are
whole. Two RFCs give opposite instructions for an IPv4 packet that has no DF bit and fits unfragmented.

| | What the translator does with the Fragment Header |
|---|---|
| RFC 6145 (2011, obsoleted) | SHOULD always include it, to tell the IPv6 side that the sender allows fragmentation. A setting to leave it out is optional |
| RFC 7915 (2016) | MUST NOT include it for packets that are not fragmented |

Both RFCs say that the header has caused trouble in practice with firewalls, and draw opposite conclusions from it.

On XLAT1 the two RFCs are one setting apart. In each of two telnet sessions from V6H to `www.lab.example`, the 14 IPv4
packets captured from the server all had DF unset. In the first, all 17 captured IPv6 packets carried the header. In
the second, with `nat64 settings fragmentation header disable`, none of 16 did. The default is on the side of the
older RFC, and the command moves the device to the newer one.

The MAP-T capture on [the MAP-T page](h4-m16-map-t.html#s2-1) shows the header as well. RFC 7599, the MAP-T standard,
refers to RFC 6145. The setting was not tried with MAP-T.

## 6. SLURM and ASPA

- **SLURM** (RFC 8416) is a file of local exceptions for the validator. It filters validated statements out and adds
  local ones, before the result goes to the routers over RTR. The exceptions are kept in one place, where all the
  routers see them and where they have a file name.
- **ASPA** is another signed object in RPKI: an AS lists the ASes that are its providers. It is in IETF drafts, not an
  RFC ([section 4.3 of the RPKI page](h6-m16-rpki.html#s4-3)).

## 7. Where the documents disagree

The documents speak for themselves here, and against each other. On the first point, the pages follow the device. The
others are not used as grounds for right and wrong answers.

- **The default of origin validation in IOS XE.** The configuration guide and the command reference each contain both
  statements. The guide says that an invalid prefix, by default, is not advertised to any peer and "will not be
  flagged as a bestpath", and at the `allow-invalid` option that using an invalid prefix as the best path "is the
  default behavior". The command reference says in its usage guidelines that an invalid prefix "will never be
  installed in the routing table", and gives "Invalid prefixes are allowed to be used as the best path" as the command
  default of `bgp bestpath prefix-validate`. On IOS XE 17.15, the invalid route had no best path.
- **MAP-T customer edge on IOS XE.** The guide says that the feature does not support the CE functionality, which
  third-party devices provide, and also gives a command that puts the router in CE mode and example configurations.
  Neither is settled by what was tried (section 1).
- **ICMP and FTP in stateful NAT64.** The restrictions of the guide say that only TCP and UDP are supported for header
  translation, while a comparison table of the same chapter lists "ICMP, TCP, UDP", and XLAT1 translates pings (the
  `icmp` lines of `show nat64 translations`). The same list says that the FTP and ICMP ALGs are not supported, and
  elsewhere the guide says that FTP64 is enabled automatically.
- **Origin validation on ASR 9000.** One place in the guide says that it is on by default, another that it is off by
  default from 6.5.1. IOS XRd 26.1.1 starts with it off.
- **Routes from iBGP on IOS XR.** RFC 8481 says that a router must evaluate the routes of every source, iBGP included,
  unless it is configured otherwise. The white paper on IOS XR says that iBGP routes are not validated, and are
  not-found without the extended community. PE1 showed no letter for them until CGN1 sent a state.
- **Where `signal ibgp` goes.** The white paper has `bgp origin-as validation signal ibgp` under the address family.
  PE1 took it directly under `router bgp`.

:::note
Section 1 summarizes what each page says about its sources. The refusals, the CE configuration and the BPA setting
come from the logs of tests on boards like the one of the unit. Section 2 follows RFC 6333 (sections 4.2, 5.3 to 5.5,
6.1 to 6.6, 11 and Appendix B.1); DS-Lite was not run. Section 3 was taken on the board of the unit, before the tasks
of origin validation (IOS XRd 26.1.1 and Catalyst 8000V 17.15.1a); the time stamps are left out, and the prompt and
the command are joined on one line. Section 4 follows RFC 8210 (sections 6 and 10). The output and the times are from
a second board (IOS XRd 26.1.1, IOS XE 17.15 (IOL) and StayRTR 0.6.4), on which the cache was stopped and both
routers, each with its own session, were read at 5, 40, 75, 110, 200 and 320 seconds. The exact moment at which either
system drops its data was not measured. Section 5 follows RFC 6145 and RFC 7915 (section 4 of each). Measured on
Catalyst 8000V 17.15.1a, with tcpdump on both sides of XLAT1. In the first session the IPv4 capture ended three
packets before the IPv6 one, and in the second, two. Both sessions were TCP; the header of other traffic was not
looked at. Section 6 follows RFC 8416 and the IETF Datatracker on 30 November 2026. Section 7: "BGP—Origin AS
Validation" (IOS XE 16), Cisco IOS IP Routing: BGP Command Reference (`bgp bestpath prefix-validate`), IP Addressing
Configuration Guide, Cisco IOS XE 17.x, "Mapping of Address and Port Using Translation" and "Stateful Network Address
Translation 64"; Routing Configuration Guide for Cisco ASR 9000, IOS XR 7.10.x, "Implementing BGP"; white paper "BGP
RPKI with XR7 on Cisco 8000" (IOS XR 7.3.1); RFC 8481 (section 4). All read in November 2026.
:::
