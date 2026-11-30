# M16 — Practice 1: sharing public addresses with CGN

These are the tasks of lab **XRT-19**, shown here so that you can read them away from the lab.
Do them in the lab workspace: the **Tasks** tab there has a Check button, staged hints and,
once a task passes, a reference solution for each task. No command examples are given on purpose.

## Ground rules

- You configure **CGN1** and **XLAT1** (Catalyst 8000V, IOS XE) and **PE1** (IOS XRd).
- The other devices are customer equipment, upstream networks (X1 and X2) and the server SRV. Do not change them, and do not change
  anything that a task does not ask for. In particular, do not change the RPKI data, the DNS zone or any service on SRV.
- The tasks do not give example commands. Each task describes the behavior that is required.
- The **Tasks** tab has a **Check** button for each task. It reads the current state of the devices and, for some tasks, runs a test.
  Leave configuration mode before you press it. The tests are as follows.
  - M16-1, M16-2: generate traffic from H1, CPE2 and V6H, and read the translation tables. Nothing is left behind.
  - M16-3: clears the counters of the access list on CE6, opens TCP sessions from X1 and reads the counters. Nothing is left behind.
- Hints open one level at a time (keyword → where to look → command). Opened hints are recorded.
- Each task also has a **How to verify** button. It is an example of checking in this order: is it in → send and count → look where
  it arrives → did anything else break. You can open it at any time and it is not recorded. Try checking by hand before you press
  Check.
- **Start over** in the **Tasks** tab puts the devices that you configure back to the state right after the lab was built.
- CGN1 and XLAT1 run **Catalyst 8000V** 17.15. PE1 runs **IOS XRd** 26.1.1 (the container form of IOS XR). The other routers run
  IOS XE 17.15 (IOL), and SRV is an Ubuntu server.

## Topology

| Link | Ends | IPv4 | IPv6 |
|---|---|---|---|
| ACCESS-A | CGN1 GigabitEthernet1 ─ SW1 ─ CPE1 Ethernet0/0, CPE2 Ethernet0/0 | 100.64.0.0/24 (CGN1 .1, CPE1 .11, CPE2 .12) | — |
| HOME-1 | CPE1 Ethernet0/1 ─ H1 Ethernet0/0 | 192.168.1.0/24 (CPE1 .1, H1 .10) | — |
| ACCESS-B | XLAT1 GigabitEthernet1 ─ SW2 ─ V6H Ethernet0/0, CE6 Ethernet0/0 | — | 2001:db8:b::/64 (XLAT1 ::1, V6H ::20, CE6 ::30) |
| CORE-1 | CGN1 GigabitEthernet2 ─ PE1 GigabitEthernet0/0/0/0 | 10.0.12.0/24 (PE1 .1, CGN1 .2) | 2001:db8:12::/64 (PE1 ::1, CGN1 ::2) |
| CORE-2 | XLAT1 GigabitEthernet2 ─ PE1 GigabitEthernet0/0/0/1 | 10.0.13.0/24 (PE1 .1, XLAT1 .3) | 2001:db8:13::/64 (PE1 ::1, XLAT1 ::3) |
| UPSTREAM-1 | PE1 GigabitEthernet0/0/0/2 ─ X1 Ethernet0/0 | 10.0.101.0/24 (PE1 .1, X1 .2) | 2001:db8:101::/64 (PE1 ::1, X1 ::2) |
| UPSTREAM-2 | PE1 GigabitEthernet0/0/0/3 ─ X2 Ethernet0/0 | 10.0.102.0/24 (PE1 .1, X2 .2) | 2001:db8:102::/64 (PE1 ::1, X2 ::2) |
| UPSTREAM-12 | X1 Ethernet0/1 ─ X2 Ethernet0/1 | 10.0.112.0/24 (X1 .1, X2 .2) | — |
| SERVICE | PE1 GigabitEthernet0/0/0/4 ─ SRV ens3 | 10.0.50.0/24 (PE1 .1, SRV .10) | 2001:db8:50::/64 (PE1 ::1, SRV ::10) |

| Device | Role | Platform | Loopback0 |
|---|---|---|---|
| CGN1 | Service provider. Exit of access segment A (NAT44) | Catalyst 8000V 17.15 | 10.255.0.2/32, 2001:db8:ff::2/128 |
| XLAT1 | Service provider. Exit of access segment B (NAT64, MAP-T) | Catalyst 8000V 17.15 | 10.255.0.3/32, 2001:db8:ff::3/128 |
| PE1 | Service provider. Upstream border and origin validation | IOS XRd 26.1.1 | 10.255.0.1/32, 2001:db8:ff::1/128 |
| CPE1, CPE2 | Subscriber routers on access segment A. CPE1 translates the home network to its own WAN address (the first stage of NAT444) | IOS XE 17.15 | — |
| H1 | Home terminal behind CPE1 | IOS XE 17.15 | — |
| V6H | IPv6-only terminal. It resolves names with the DNS64 service on SRV | IOS XE 17.15 | — |
| CE6 | Stands in for a MAP customer edge. It only counts the packets that the border relay delivers | IOS XE 17.15 | — |
| X1 | Upstream, AS 65010. Server addresses 203.0.113.1 and 203.0.113.129, and 2001:db8:f00::1 and 2001:db8:f00:8000::1 | IOS XE 17.15 | — |
| X2 | Upstream, AS 65020. It also advertises routes that do not belong to it | IOS XE 17.15 | — |
| SRV | RPKI cache (RTR on TCP 8282), DNS64 and the zone lab.example | Ubuntu 24.04 | — |

- The service provider is **AS 65000**. PE1, CGN1 and XLAT1 run the IS-IS instance `CORE` (level 2, IPv4 and IPv6, single topology) and
  iBGP between loopbacks (IPv4 address family). CGN1 and XLAT1 each have one iBGP session, with PE1, and PE1 sets the next hop of the
  routes it passes to them to itself.
- PE1 has eBGP with X1 and X2 for IPv4 and IPv6. PE1 advertises the aggregate 198.51.100.0/24 to the upstreams.
- X1 advertises 203.0.113.0/24. X2 advertises 192.0.2.0/24, 192.0.2.128/25, 192.0.2.192/26, 203.0.113.128/25 and 10.99.0.0/16. Through
  the link between them, X1 and X2 also pass each other's routes to PE1. In IPv6, X1 advertises 2001:db8:f00::/48 and X2 advertises
  2001:db8:f00:8000::/49.
- The RPKI cache on SRV holds these authorizations (VRPs): 203.0.113.0/24 for AS 65010 with maximum length 24, 192.0.2.0/24 for
  AS 65020 with maximum length 25, 198.51.100.0/24 for AS 65000 with maximum length 24, and 2001:db8:f00::/48 for AS 65010 with
  maximum length 48.
- The DNS64 service on SRV uses the prefix **2001:db8:64::/96**. The zone lab.example has `www` (203.0.113.1, IPv4 only).
- XLAT1 already advertises 198.51.100.32/27 and 198.51.100.96/27 in iBGP and has routes to 2001:db8:100::/56 and 2001:db8:200::/57
  through CE6. They are for MAP.

## M16 — IPv6 transition and origin validation

### Task M16-1
<p class="tolab"><a href="/_learn?id=XRT-19&amp;step=m16t1">Open in the lab workspace</a> — Read: <a href="h0-m16-cgn.html#s2-1">2.1 Two stages, packet by packet</a> · <a href="h0-m16-cgn.html#s2-2">2.2 What the CGN mode changes: nothing about the destination is kept</a> · <a href="h0-m16-cgn.html#s3-1">3.1 Configuration on CGN1</a></p>


The subscribers of access segment A use the shared address space **100.64.0.0/10** of RFC 6598. Let them share a few public addresses.

- On CGN1, translate traffic from 100.64.0.0/10 to the addresses 198.51.100.65 to 198.51.100.78.
- The translation table of CGN1 must not keep the destination of each flow, because the number of subscribers is large.
- All the flows of one subscriber must leave from the same public address, and one public address must serve no more than **60**
  subscribers.
- H1 and CPE2 must reach 203.0.113.1 by ping and by TCP. Return traffic must find its way back to CGN1 from the upstreams.
- Do not advertise any part of 100.64.0.0/10 to other networks.
