# M6 supplement — Summary: the parts and how they fit

This page puts the parts added on the last three pages back into one picture.

## 1. The picture

The circled numbers give the order in which the backup path for 203.0.113.0/24 reaches PE1 (① to ③), the order of
events when PE2 fails (④ to ⑥), and the three sessions with the outside and what protects them (⑦ to ⑨). The iBGP
sessions run between loopbacks, so the routes in ① and ② pass through P1, but P1 does not speak BGP; it only carries
them as packets.

:::topo
nodes:
  CE1: [0, 1]
  PE1: {at: [1.5, 1], label: "PE1 (ingress)"}
  P1: {at: [3.15, 1], label: "P1 (no BGP)"}
  RR1: {at: [3.15, 2.4], label: "RR1 (RR)"}
  PE2: {at: [4.65, 0], label: "PE2 (primary)"}
  PE3: {at: [4.65, 2], label: "PE3 (backup)"}
  X1: [6.25, 0]
  X2: [6.25, 2]
  T: {at: [7.45, 1], kind: host, label: "T"}
links:
  - [CE1, PE1, "⑦ prefix\nlimit"]
  - [PE1, P1, "③ gets both\n⑤ uses backup"]
  - [P1, PE2, "④ fails"]
  - [P1, PE3, "① sends the backup\n⑤ new path"]
  - [P1, RR1, "② reflects both"]
  - [PE2, X1, "⑧ GTSM\ndampening\naggregation"]
  - [PE3, X2, "⑥ new path\n⑨ TCP-AO,\naggregation"]
  - [X1, T, ""]
  - [X2, T, "⑥"]
  - [X1, X2, ""]
:::


How the backup path arrives:

- ① PE3 sends the route learned from X2 to RR1 as a backup (ADD-PATH send).
- ② RR1 reflects both paths, the best from PE2 and the backup from PE3, to PE1 (send and receive).
- ③ PE1 takes both and installs the backup in the RIB and CEF next to the best (receive and PIC).

The moment PE2 fails:

- ④ The link between PE2 and P1 goes down, and IS-IS removes PE2's loopback.
- ⑤ PE1's CEF switches to the backup without waiting for BGP.
- ⑥ The packets reach PE3, and PE3 also switches to its backup through X2. Without a backup on PE3, they are dropped there.

The three sessions with the outside:

- ⑦ CE1–PE1: the prefix limit (maximum-prefix).
- ⑧ PE2–X1: GTSM, dampening and aggregation.
- ⑨ PE3–X2: TCP-AO and aggregation.

## 2. Three questions

**Who tells whom about the second path?** PE3 tells RR1, and RR1 tells PE1. Paths flow only where the sender has
announced send and the receiver has announced receive, and a route policy on the sending side decides what to send.

**When PE2 disappears, who switches first?** CEF. BGP waits for the next-hop tracking delay (for IPv4 unicast, 3 seconds
critical by default), so without a backup in CEF, packets are dropped in the meantime. With a backup on PE1 alone, the
same wait happens on PE3 at ⑥, and the gap stays at about 3 seconds. With a backup on PE3 as well, it drops to about
0.2 seconds.

**What does each protection of the outside sessions stop?** The five protections look at different things and stop
different things.

| Protection | What it looks at | What it stops |
|---|---|---|
| GTSM | The TTL of arriving packets | Packets sent from far away (they arrive with a TTL below the minimum) |
| TCP-AO, MD5 authentication | A MAC or digest on each segment, computed from a key | Segments made by anyone who does not know the key (forged resets, for example) |
| maximum-prefix | The number of routes accepted from one neighbor | Routes beyond the set number; by default the whole session is torn down |
| Dampening | Each route's flaps (the penalty) | Routes that keep flapping: left unused, and not advertised, for a while |
| Aggregation (summary-only) | The routes inside the aggregate's range | The advertisement of the more specific routes |

The first two protect the session; the last three protect the routes. GTSM and TCP-AO are configured on both ends: with
GTSM on one end only, or with TCP-AO key IDs that do not match, the session does not come up. The last three work inside
the router they are configured on.

## 3. Words and parts

These are the words of this supplement.

| Word | What it is |
|---|---|
| Additional paths (ADD-PATH) | A BGP extension that sends a neighbor more than the best path for a prefix (RFC 7911). The capability is exchanged in the OPEN message, per address family, with send and receive as separate directions |
| Path ID | The identifier given to each path sent with ADD-PATH. It lets the receiver tell apart different paths for the same prefix (`Received Path ID`, `Local Path ID`) |
| Backup path | The best of the paths left after removing all paths that share the best path's next hop. IOS XR computes it with `set path-selection backup 1` in a route policy |
| best-external | When a router's best path is an iBGP path, it advertises the best of its eBGP paths to its iBGP neighbors. Cisco documents it for the VPN, VRF and labelled-unicast address families, and says that without labels it may create a routing loop. Not used in this supplement (see the appendix) |
| PIC | Installing a backup path next to the best one in the forwarding table, and switching to it, whatever the number of prefixes, as soon as the best path's next hop becomes unusable. PIC Edge covers the failure of an exit PE or link, PIC Core a change of path inside the core; this supplement configures PIC Edge (the difference is in the appendix) |
| Next-hop tracking | BGP watching the IGP route to each next hop and running path selection again when it changes, after a delay (the trigger delay). The IOS XR default for IPv4 unicast is 3 seconds (critical) and 10 seconds (non-critical) |
| GTSM (TTL security) | Both ends send with TTL 255, and the receiver drops packets whose TTL is below a minimum (RFC 5082). It relies on the TTL dropping by 1 at each router |
| MD5 authentication | Adding to each TCP segment an MD5 digest computed from a shared password (RFC 2385). On IOS XR, `password` under the neighbor; on IOS XE, `neighbor … password` |
| TCP-AO | The TCP authentication option that replaces MD5 authentication (RFC 5925). It computes a MAC with a key and an algorithm from a key chain (such as AES-128-CMAC-96), and keys can be changed |
| Key chain | A list of keys. Each key has an ID, a key string, an algorithm and lifetimes |
| KeyID, SendID, ReceiveID | The KeyID is the key number a TCP-AO segment carries. The sender puts its SendID there, and the receiver looks it up as its own ReceiveID. Your SendID must match the neighbor's ReceiveID |
| maximum-prefix (the prefix limit) | The most routes accepted from one neighbor, and the threshold for a warning (75% by default). Past the limit, by default, the router sends a Cease notification and tears the session down |
| Route flap dampening | Adding a penalty to a route each time it flaps, and suppressing it (not using it, not advertising it) once the penalty passes a threshold (RFC 2439) |
| Penalty, half-life | The value that grows by 1000 with each flap, and the time it takes to fall by half (15 minutes by default) |
| suppress, reuse, max suppress time | The penalty at which suppression starts (2000 by default), the penalty at which it ends (750 by default), and the longest a route can stay suppressed (four times the half-life by default, 60 minutes) |
| Aggregation (`aggregate-address`) | While a route inside a range is in the BGP table, creating one route for the whole range and advertising it |
| summary-only, suppress-route | summary-only stops the advertisement of all the more specific routes. suppress-route, in the aggregate's route policy, stops only the routes it selects (it does the job of IOS's suppress-map) |
| atomic-aggregate | An attribute saying that aggregation lost information (such as AS paths) from the more specific routes. It is set on an aggregate without `as-set` |

## 4. Easy to mix up

- **Capabilities are exchanged only when a session comes up.** ADD-PATH send and receive are announced in the OPEN
  message, so adding the configuration does nothing to a session that is already up. To bring it up again, use
  `clear bgp <neighbor>`. `clear bgp ipv4 unicast <neighbor>` wants `soft` or `long-lived-stale` after it; on its own it
  answers `% Incomplete command.`
- **Send and receive are directions, per router.** Paths flow only where the sender has announced send and the
  receiver has announced receive. On this board PE3 sends, RR1 does both, and PE1 receives. Send only announces the
  capability; which paths to send is decided by the route policy under `additional-paths selection`.
- **Advertise and install.** After `set path-selection backup 1`, `advertise` sends the backup to neighbors, and
  `install` puts it into the router's own RIB and CEF. RR1 is off the forwarding path, so it only advertises; PE1 only
  installs; PE3 does both.
- **ADD-PATH and PIC sit on different planes.** ADD-PATH is a control-plane feature: it changes how many paths BGP
  sends a neighbor. PIC is a forwarding-plane feature: it changes what CEF holds in advance. PIC needs a path in the
  table to use as a backup, and on this board it is ADD-PATH that brings that path to PE1.
- **GTSM is written differently on each OS.** IOS XR's `ttl-security` takes no hop count and accepts TTL 255 only.
  IOS XE's `neighbor … ttl-security hops <n>` accepts 255−n and above (254 and above with `hops 1`). Both send with TTL
  255. The IOS XE documentation says the command has no effect on outgoing packets, but IOS XE 17.15 sends with 255.
- **On IOS XR, `keychain` under a neighbor is not MD5 authentication.** The IOS XR form of RFC 2385 MD5 authentication
  is `password` under the neighbor, and it works with IOS XE's `neighbor … password`. `keychain` under the neighbor is a
  different method and does not work with IOS XE's `password`. TCP-AO is `ao` under the neighbor. A neighbor can use
  only one of the three.
- **By default, maximum-prefix leaves the session down.** A session torn down for passing the limit stays down until
  `clear bgp <neighbor>`, unless `restart` is configured. `warning-only` only logs; `discard-extra-paths` keeps the
  session and drops the routes beyond the limit. The limit holds, and every route from that session is gone.
- **Dampening does not count peer resets.** The penalty grows with the flaps of a route; when routes disappear because
  the session with the neighbor was reset, no penalty is added. A suppressed route comes back when its penalty falls
  below the reuse value, when the max suppress time has passed, or with
  `clear bgp ipv4 unicast dampening`.
- **summary-only stops the more specific routes too.** `aggregate-address` alone advertises both the aggregate and the
  more specific routes. With `summary-only`, the more specific routes are advertised to no neighbor (`s` at the start of
  the line in `show bgp`). To stop only some of them, use `suppress-route` in the aggregate's route policy.

## 5. Where each part is configured

The configuration examples are on the earlier pages; this table only says which router, and where. The IOS XR
rows are under `router bgp 65000`, and the IOS XE rows under `router bgp 65100` (the key chains and IOS XR's
`tcp ao` are global).

| Part | Router | Where |
|---|---|---|
| Sending additional paths | PE3 | A `route-policy` (`set path-selection backup 1 …`), and `additional-paths send` and `additional-paths selection route-policy <name>` under `address-family ipv4 unicast` |
| Receiving and sending additional paths | RR1 | A `route-policy` (as above), and `additional-paths receive`, `additional-paths send` and `additional-paths selection route-policy <name>` under `address-family ipv4 unicast` |
| Receiving additional paths | PE1 | `additional-paths receive` under `address-family ipv4 unicast` |
| Installing the backup (PIC) | PE1, PE3 | A `route-policy` that includes `install`, attached with `additional-paths selection route-policy <name>` under `address-family ipv4 unicast` |
| GTSM | PE2 | `ttl-security` under `neighbor 172.16.2.1` |
| GTSM | X1 | `neighbor 172.16.2.254 ttl-security hops <n>` |
| TCP-AO | PE3 | Global `key chain <name>` → `key <ID>` (key string, algorithm, lifetimes); global `tcp ao` → `keychain <name>` → `key <ID> SendID <n> ReceiveID <n>`; `ao <name> include-tcp-options …` under `neighbor 172.16.3.1` |
| TCP-AO | X2 | Global `key chain <name> tcp` → `key <ID>` (`send-id`, `recv-id`, key string, algorithm); `neighbor 172.16.3.254 ao <name> …` |
| MD5 authentication (not used on this board) | — | On IOS XR, `password` under the neighbor; on IOS XE, `neighbor … password` |
| maximum-prefix | PE1 | `maximum-prefix <maximum> <threshold %> …` under `neighbor 172.16.1.1` → `address-family ipv4 unicast` |
| Dampening | PE2 | `bgp dampening …` under `address-family ipv4 unicast` |
| Aggregation | PE2, PE3 | `aggregate-address <prefix> …` under `address-family ipv4 unicast` |

On IOS XR, each BGP part goes into one of three levels inside `router bgp`. What protects the session sits directly
under the neighbor, the number of routes under the neighbor's address family, and ADD-PATH, PIC, dampening and
aggregation under the process's address family. That is the same rule as in M6: session settings directly under the
neighbor, route settings under an address family. The exceptions are the key chains and `tcp ao`, which are global,
and that is about all.

:::note
The outputs and measurements are sourced on each page. Where each part is configured was checked on XRT-17 (PE1 on
IOS XRv 9000 26.1.1, the other XR routers on IOS XRd 26.1.1) with the task values.
:::
