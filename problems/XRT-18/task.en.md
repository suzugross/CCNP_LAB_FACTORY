# XR Track 18 — Traffic engineering

This lab is the practice part of the XR track unit **M15 Traffic engineering (RSVP-TE)**. The unit pages are "The TE foundation:
IGP extensions and CSPF" (task M15-1), "Building a tunnel: RSVP and steering traffic" (task M15-2), "Choosing the path: constraints,
priority and reoptimization" (tasks M15-3 and M15-4) and "Fast Reroute" (task M15-5). Read each page, then work through the tasks
here in order.

## Ground rules

- You configure **PE1** (IOS XRv 9000), **PE2**, **P1**, **P2** (IOS XRd), and **P3** and **P4** (IOS XE).
- **CE1** and **CE2** are customer routers. Do not change them, and do not change anything that a task does not ask for.
- The tasks do not give example commands. Each task describes the behavior that is required.
- The **Tasks** tab has a **Check** button for each task. It reads the current state of the routers and, for some tasks, runs a
  test. Leave configuration mode before you press it. The tests are as follows, and each one puts things back when it ends.
  - M15-3: shuts down the interface of P3 toward P4 (Ethernet0/2), checks what tunnel-te10 does, brings the interface back and
    reoptimizes the tunnels on PE1. One run takes one to three minutes.
  - M15-5: shuts down the interface of P1 toward P2 (GigabitEthernet0/0/0/1), then the interface of PE1 toward P1
    (GigabitEthernet0/0/0/0), one at a time. During each failure it reads the Fast Reroute state and the labels on a traceroute
    from CE1. It then brings the interface back and reoptimizes the tunnels on PE1. One run takes several minutes.
- Hints open one level at a time (keyword → where to look → command). Opened hints are recorded.
- Each task also has a **How to verify** button. It is an example of checking in this order: is it in → send and count → look where
  it arrives → did anything else break. You can open it at any time and it is not recorded. Try checking by hand before you press
  Check.
- **Start over** in the **Tasks** tab puts the routers back to the state right after the lab was built.
- PE1 runs **IOS XRv 9000** 26.1.1. PE2, P1 and P2 run **IOS XRd** 26.1.1 (the container form of IOS XR). P3, P4, CE1 and CE2 run
  IOS XE 17.15 (IOL).

## Topology

| Link | Ends | Addresses | IS-IS metric |
|---|---|---|---|
| CORE-1 | PE1 GigabitEthernet0/0/0/0 ─ P1 GigabitEthernet0/0/0/0 | 10.0.13.0/24 (PE1 .1, P1 .3) | 10 |
| CORE-2 | P1 GigabitEthernet0/0/0/1 ─ P2 GigabitEthernet0/0/0/0 | 10.0.34.0/24 (P1 .3, P2 .4) | 10 |
| CORE-3 | P2 GigabitEthernet0/0/0/1 ─ PE2 GigabitEthernet0/0/0/0 | 10.0.24.0/24 (P2 .4, PE2 .2) | 10 |
| CORE-4 | PE1 GigabitEthernet0/0/0/1 ─ P3 Ethernet0/0 | 10.0.15.0/24 (PE1 .1, P3 .5) | 20 |
| CORE-5 | P1 GigabitEthernet0/0/0/2 ─ P3 Ethernet0/1 | 10.0.35.0/24 (P1 .3, P3 .5) | 10 |
| CORE-6 | P2 GigabitEthernet0/0/0/2 ─ P4 Ethernet0/1 | 10.0.46.0/24 (P2 .4, P4 .6) | 10 |
| CORE-7 | P3 Ethernet0/2 ─ P4 Ethernet0/0 | 10.0.56.0/24 (P3 .5, P4 .6) | 20 |
| CORE-8 | P4 Ethernet0/2 ─ PE2 GigabitEthernet0/0/0/1 | 10.0.26.0/24 (P4 .6, PE2 .2) | 20 |
| CUSTOMER-1 | PE1 GigabitEthernet0/0/0/2 ─ CE1 Ethernet0/0 | 172.16.1.0/24 (CE1 .1, PE1 .254) | passive |
| CUSTOMER-2 | PE2 GigabitEthernet0/0/0/2 ─ CE2 Ethernet0/0 | 172.16.2.0/24 (CE2 .1, PE2 .254) | passive |

| Device | Role | Platform | Loopback0 |
|---|---|---|---|
| PE1 | Provider edge | IOS XRv 9000 26.1.1 | 10.255.0.1/32 |
| PE2 | Provider edge | IOS XRd 26.1.1 | 10.255.0.2/32 |
| P1 | Provider core | IOS XRd 26.1.1 | 10.255.0.3/32 |
| P2 | Provider core | IOS XRd 26.1.1 | 10.255.0.4/32 |
| P3 | Provider core | IOS XE 17.15 | 10.255.0.5/32 |
| P4 | Provider core | IOS XE 17.15 | 10.255.0.6/32 |
| CE1 | Customer. Default route to PE1 | IOS XE 17.15 | — |
| CE2 | Customer. Default route to PE2. Loopback1 172.17.2.1/24 | IOS XE 17.15 | — |

- The six core routers run the IS-IS instance `CORE` (level 2, wide metrics). Nothing else is configured on them: no LDP, no TE and
  no RSVP.
- PE2 has a static route to 172.17.2.0/24 through CE2. This route is not advertised into IS-IS.

## M15 — Traffic engineering

### Task M15-1

Prepare the core for traffic engineering.

- On all eight core links, on both ends, enable MPLS TE and RSVP. Each link must allow **200 Mbps** to be reserved.
- IS-IS must carry the TE information at level 2. Use Loopback0 as the TE router ID on every router.
- PE1 and P3 must both see all six routers and all eight links in their TE topology.

### Task M15-2

Carry the traffic between CE1 and CE2 in TE tunnels.

- Create **tunnel-te10** on PE1 toward PE2 and **tunnel-te10** on PE2 toward PE1. Each one reserves **20 Mbps** and uses a dynamically
  calculated path.
- Traffic between 172.16.1.0/24 and 172.16.2.0/24 must use these tunnels in both directions, without static routes.
- The other routers must not learn the tunnels as links in IS-IS.

### Task M15-3

- tunnel-te10 **on PE1** must use the path PE1 → P3 → P4 → PE2, with every hop specified strictly. If this path is not available, the
  tunnel must come up on a dynamically calculated path instead.
- The link **from P1 to P2** is being kept free for maintenance. Mark this direction of the link with an attribute value. You may choose the value.
- Create **tunnel-te20** on PE1 toward PE2. It reserves **30 Mbps**, uses a dynamically calculated path and must not cross a link that
  carries this mark. It is not used for customer traffic yet.
- Tunnels that do not ask to avoid the mark must still be able to use the link from P1 to P2.

### Task M15-4

Two more tunnels from PE1 to PE2 compete for the path through P1 and P2. Neither is used for customer traffic yet, and both use
dynamically calculated paths.

- **tunnel-te50** reserves **120 Mbps** and keeps the default priorities.
- **tunnel-te40** reserves **100 Mbps**. It must get the path through P1 and P2 even when tunnel-te50 is already there. Use **4** for both
  its setup priority and its hold priority.
- When both are up, tunnel-te40 must be on PE1 → P1 → P2 → PE2, and tunnel-te50 must be on PE1 → P3 → P4 → PE2.
- PE1 must look for better paths for its tunnels every **300 seconds**.

### Task M15-5

A premium service at 172.17.2.0/24 behind CE2 needs protection against failures in the core.

- Create **tunnel-te30** on PE1 toward PE2. It reserves **30 Mbps** and uses the path PE1 → P1 → P2 → PE2, with every hop specified
  strictly. It must request Fast Reroute with **node protection**.
- On PE1, send the traffic to 172.17.2.0/24 into tunnel-te30. Do not advertise this route.
- **P1** must protect tunnel-te30 against a failure of the **link from P1 to P2**, with a backup tunnel to P2 through P3 and P4.
- **PE1** must protect tunnel-te30 against a failure of the **node P1**, with a backup tunnel to P2 through P3 and P4.
- Backup tunnels reserve no bandwidth.
