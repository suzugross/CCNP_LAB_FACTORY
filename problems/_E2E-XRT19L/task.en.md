# XR Track 19 — IPv6 transition and origin validation

This lab is the practice part of the XR track unit **M16 IPv6 transition and BGP origin validation**. The unit pages are "Running out
of addresses: NAT444 and CGN" (task M16-1), "From an IPv6-only side to IPv4: NAT64 and DNS64" (task M16-2), "Sharing addresses: MAP-T,
MAP-E and DS-Lite" (task M16-3) and "Who may originate this route: RPKI, origin validation and BGPsec" (tasks M16-4, M16-5 and M16-6).
Read each page, then work through the tasks here in order.

## Ground rules

- You configure **CGN1** and **XLAT1** (Catalyst 8000V, IOS XE) and **PE1** (IOS XRd).
- The other devices are customer equipment, upstream networks (X1 and X2) and the server SRV. Do not change them, and do not change
  anything that a task does not ask for. In particular, do not change the RPKI data, the DNS zone or any service on SRV.
- The tasks do not give example commands. Each task describes the behavior that is required.
- The **Tasks** tab has a **Check** button for each task. It reads the current state of the devices and, for some tasks, runs a test.
  Leave configuration mode before you press it. The tests are as follows.
  - M16-1, M16-2: generate traffic from H1, CPE2 and V6H, and read the translation tables. Nothing is left behind.
  - M16-3: opens a TCP session from the PC in the home behind CE6 to X1. It also clears the counters on CE6, opens TCP sessions from X1 and reads the counters. Nothing is left behind.
- Hints open one level at a time (keyword → where to look → command). Opened hints are recorded.
- Each task also has a **How to verify** button. It is an example of checking in this order: is it in → send and count → look where
  it arrives → did anything else break. You can open it at any time and it is not recorded. Try checking by hand before you press
  Check.
- **Start over** in the **Tasks** tab puts the devices that you configure back to the state right after the lab was built.
- CGN1 and XLAT1 run **Catalyst 8000V** 17.15. PE1 runs **IOS XRd** 26.1.1 (the container form of IOS XR). The other routers run
  IOS XE 17.15 (IOL), and SRV and CE6 are Ubuntu servers.

## Topology

| Link | Ends | IPv4 | IPv6 |
|---|---|---|---|
| ACCESS-A | CGN1 GigabitEthernet1 ─ SW1 ─ CPE1 Ethernet0/0, CPE2 Ethernet0/0 | 100.64.0.0/24 (CGN1 .1, CPE1 .11, CPE2 .12) | — |
| HOME-1 | CPE1 Ethernet0/1 ─ H1 Ethernet0/0 | 192.168.1.0/24 (CPE1 .1, H1 .10) | — |
| ACCESS-B | XLAT1 GigabitEthernet1 ─ SW2 ─ V6H Ethernet0/0, CE6 ens3 | — | 2001:db8:b::/64 (XLAT1 ::1, V6H ::20, CE6 ::30) |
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
| CE6 | A MAP-T customer edge (NAPT44 and translation), with a PC in the home behind it (192.168.6.10). It is already configured; `sudo mapce` shows its state | Ubuntu 24.04 (Jool 4.2.0-rc3) | — |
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

The subscribers of access segment A use the shared address space **100.64.0.0/10** of RFC 6598. Let them share a few public addresses.

- On CGN1, translate traffic from 100.64.0.0/10 to the addresses 198.51.100.65 to 198.51.100.78.
- The translation table of CGN1 must not keep the destination of each flow, because the number of subscribers is large.
- All the flows of one subscriber must leave from the same public address, and one public address must serve no more than **60**
  subscribers.
- H1 and CPE2 must reach 203.0.113.1 by ping and by TCP. Return traffic must find its way back to CGN1 from the upstreams.
- Do not advertise any part of 100.64.0.0/10 to other networks.

### Task M16-2

The subscribers of access segment B have IPv6 only. Let V6H reach IPv4 servers by name.

- V6H must reach `www.lab.example`, whose only address is the IPv4 address 203.0.113.1.
- Translate only the traffic of V6H, to the IPv4 addresses 198.51.100.81 to 198.51.100.94. CE6 is on the same segment, and its traffic
  must not be translated.
- Use the same IPv6 prefix for IPv4 addresses that the DNS64 service on SRV uses.
- The IPv4 addresses must be reachable from the upstreams.

### Task M16-3

Make XLAT1 the border relay (BR) of a MAP-T domain, so that IPv4 packets for 198.51.100.96/28 reach the customer edges.

- **8** customer edges share each IPv4 address of 198.51.100.96/28. Every customer edge gets the same number of ports, and ports below 1024
  are not used.
- The customer edge on CE6 has the IPv4 address 198.51.100.101 and **port set identifier (PSID) 3**. Its end-user IPv6 prefix is
  2001:db8:200:2b::/64, and the customer edges follow the addressing of RFC 7597.
- The IPv6 prefix that XLAT1 uses for destinations outside the domain is 2001:db8:4646::/64.
- The PC in the home behind CE6 (192.168.6.10) must be able to connect to TCP port 22 of the server on X1 (203.0.113.1).
- A TCP connection from X1 to port 5510 of 198.51.100.101 must arrive at the MAP address of this customer edge.
- Connections to the ports of other customer edges must not arrive at that address. They must leave for the other end-user prefixes.

### Task M16-4

Make PE1 check the origin of IPv4 routes.

- PE1 must use the RPKI cache on SRV (10.0.50.10, TCP port 8282). It must ask the cache for changes every **60** seconds, and must go on
  using the data for **300** seconds if the cache is lost.
- PE1 must not select any IPv4 route whose origin is invalid. The invalid routes must stay in the BGP table of PE1.
- Routes whose origin cannot be checked must continue to be used.
- After this, PE1 must reach 203.0.113.129 even though X2 advertises 203.0.113.128/25.

### Task M16-5

- PE1 must discard the IPv4 routes with invalid origin that it receives **from X2** when it receives them. Routes received from other
  neighbors must not be discarded.
- For the IPv4 routes from X2 whose origin cannot be checked, PE1 must prefer another path to the same destination when there is one.
  Use local preference **80**.
- CGN1 and XLAT1 do not connect to the RPKI cache. They must learn the result of the check that PE1 made, over iBGP, and show it in their
  own BGP tables.

### Task M16-6

Your predecessor on PE1 tried to add origin validation for IPv6. IPv4 is being checked, but traffic to 2001:db8:f00:8000::1 (X1) is still
carried to X2, which advertises 2001:db8:f00:8000::/49.

- PE1 must reach 2001:db8:f00:8000::1.
- The route that carries the traffic to X2 must stay in the BGP table of PE1. It must not be selected.
- The checks for IPv4 and every route that is not involved must not change.
