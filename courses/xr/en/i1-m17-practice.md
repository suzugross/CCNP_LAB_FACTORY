# M17 — Practice: origin validation

These are the tasks of lab **XRT-21**, shown here so that you can read them away from the lab.
Do them in the lab workspace: the **Tasks** tab there has a Check button, staged hints and,
once a task passes, a reference solution for each task. No command examples are given on purpose.

## Ground rules

- You configure **PE1** (IOS XRd), and **CGN1** and **XLAT1** (Catalyst 8000V, IOS XE).
- The other devices are upstream networks (X1 and X2) and the server SRV. Do not change them, and do not change anything that a task
  does not ask for. In particular, do not change the RPKI data or any service on SRV.
- The tasks do not give example commands. Each task describes the behavior that is required.
- The **Tasks** tab has a **Check** button for each task. It reads the current state of the devices and sends pings from PE1. Leave
  configuration mode before you press it. Nothing is left behind.
- Hints open one level at a time (keyword → where to look → command). Opened hints are recorded.
- Each task also has a **How to verify** button. It is an example of checking in this order: is it in → send and count → look where
  it arrives → did anything else break. You can open it at any time and it is not recorded. Try checking by hand before you press
  Check.
- **Start over** in the **Tasks** tab puts the devices that you configure back to the state right after the lab was built.
- PE1 runs **IOS XRd** 26.1.1 (the container form of IOS XR). CGN1 and XLAT1 run **Catalyst 8000V** 17.15, X1 and X2 run IOS XE 17.15
  (IOL), and SRV is an Ubuntu server.

## Topology

| Link | Ends | IPv4 | IPv6 |
|---|---|---|---|
| CORE-1 | CGN1 GigabitEthernet2 ─ PE1 GigabitEthernet0/0/0/0 | 10.0.12.0/24 (PE1 .1, CGN1 .2) | 2001:db8:12::/64 (PE1 ::1, CGN1 ::2) |
| CORE-2 | XLAT1 GigabitEthernet2 ─ PE1 GigabitEthernet0/0/0/1 | 10.0.13.0/24 (PE1 .1, XLAT1 .3) | 2001:db8:13::/64 (PE1 ::1, XLAT1 ::3) |
| UPSTREAM-1 | PE1 GigabitEthernet0/0/0/2 ─ X1 Ethernet0/0 | 10.0.101.0/24 (PE1 .1, X1 .2) | 2001:db8:101::/64 (PE1 ::1, X1 ::2) |
| UPSTREAM-2 | PE1 GigabitEthernet0/0/0/3 ─ X2 Ethernet0/0 | 10.0.102.0/24 (PE1 .1, X2 .2) | 2001:db8:102::/64 (PE1 ::1, X2 ::2) |
| UPSTREAM-12 | X1 Ethernet0/1 ─ X2 Ethernet0/1 | 10.0.112.0/24 (X1 .1, X2 .2) | — |
| SERVICE | PE1 GigabitEthernet0/0/0/4 ─ SRV ens3 | 10.0.50.0/24 (PE1 .1, SRV .10) | 2001:db8:50::/64 (PE1 ::1, SRV ::10) |

| Device | Role | Platform | Loopback0 |
|---|---|---|---|
| CGN1 | Service provider. Exit of access segment A in the M16 lab. Here it is an iBGP neighbor of PE1 | Catalyst 8000V 17.15 | 10.255.0.2/32, 2001:db8:ff::2/128 |
| XLAT1 | Service provider. Exit of access segment B in the M16 lab. Here it is an iBGP neighbor of PE1 | Catalyst 8000V 17.15 | 10.255.0.3/32, 2001:db8:ff::3/128 |
| PE1 | Service provider. Upstream border and origin validation | IOS XRd 26.1.1 | 10.255.0.1/32, 2001:db8:ff::1/128 |
| X1 | Upstream, AS 65010. Server addresses 203.0.113.1 and 203.0.113.129, and 2001:db8:f00::1 and 2001:db8:f00:8000::1 | IOS XE 17.15 | — |
| X2 | Upstream, AS 65020. It also advertises routes that do not belong to it | IOS XE 17.15 | — |
| SRV | RPKI cache (RTR on TCP 8282) | Ubuntu 24.04 | — |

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
- XLAT1 already advertises 198.51.100.32/27 and 198.51.100.96/27 in iBGP. They are for MAP in the M16 lab.

## M17 — BGP origin validation

### Task M17-1
<p class="tolab"><a href="/_learn?id=XRT-21&amp;step=m17t1">Open in the lab workspace</a> — Read: <a href="i0-m17-rpki.html#s2-1">2.1 From the address holder to the router</a> · <a href="i0-m17-rpki.html#s2-2">2.2 The three states</a> · <a href="i0-m17-rpki.html#s3-1">3.1 The cache, the states and the best path</a></p>


Make PE1 check the origin of IPv4 routes.

- PE1 must use the RPKI cache on SRV (10.0.50.10, TCP port 8282). It must ask the cache for changes every **60** seconds, and must go on
  using the data for **300** seconds if the cache is lost.
- PE1 must not select any IPv4 route whose origin is invalid. The invalid routes must stay in the BGP table of PE1.
- Routes whose origin cannot be checked must continue to be used.
- After this, PE1 must reach 203.0.113.129 even though X2 advertises 203.0.113.128/25.

### Task M17-2
<p class="tolab"><a href="/_learn?id=XRT-21&amp;step=m17t2">Open in the lab workspace</a> — Read: <a href="i0-m17-rpki.html#s3-2">3.2 Dropping on receipt</a> · <a href="i0-m17-rpki.html#s3-3">3.3 Carrying the result over iBGP</a></p>


- PE1 must discard the IPv4 routes with invalid origin that it receives **from X2** when it receives them. Routes received from other
  neighbors must not be discarded.
- For the IPv4 routes from X2 whose origin cannot be checked, PE1 must prefer another path to the same destination when there is one.
  Use local preference **80**.
- CGN1 and XLAT1 do not connect to the RPKI cache. They must learn the result of the check that PE1 made, over iBGP, and show it in their
  own BGP tables.

### Task M17-3
<p class="tolab"><a href="/_learn?id=XRT-21&amp;step=m17t3">Open in the lab workspace</a> — Read: <a href="i0-m17-rpki.html#s3-1">3.1 The cache, the states and the best path</a> · <a href="i0-m17-rpki.html#s3-4">3.4 IPv6 and the router's own authorizations</a></p>


Your predecessor on PE1 tried to add origin validation for IPv6. IPv4 is being checked, but traffic to 2001:db8:f00:8000::1 (X1) is still
carried to X2, which advertises 2001:db8:f00:8000::/49.

- PE1 must reach 2001:db8:f00:8000::1.
- The route that carries the traffic to X2 must stay in the BGP table of PE1. It must not be selected.
- The checks for IPv4 and every route that is not involved must not change.
