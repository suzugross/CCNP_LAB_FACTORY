# M16 — Who may originate this route: RPKI, origin validation and BGPsec

BGP passes on what it is told. This page is about a question that it does not ask: may the AS that originated this route
announce this prefix? It covers RPKI, the data that answers the question, how IOS XR and IOS XE use the answer (origin
validation), and BGPsec, which covers the rest of the path.

It is 1.5.e of the blueprint (BGPsec), together with the RPKI that BGPsec rests on. Tasks M16-4, M16-5 and M16-6 of the lab
use sections 2 and 3. The other pages of the unit are [Running out of addresses](h0-m16-cgn.html),
[From an IPv6-only side to IPv4](h2-m16-nat64.html) and [Sharing addresses](h4-m16-map-t.html).

## 1. What it is good for

### 1.1 The problem: a route from the wrong AS, and nobody objects

PE1 of AS 65000 has two upstreams. X1 (AS 65010) holds the block 203.0.113.0/24 and the server 203.0.113.129. X2 (AS 65020)
holds 192.0.2.0/24. X2 also announces 203.0.113.128/25, which is half of X1's block, and 192.0.2.192/26, a fine slice of its
own. X1 and X2 pass each other's routes on, so PE1 hears the IPv4 routes twice.

:::topo
nodes:
  CGN1: {at: [0, 0], label: "CGN1"}
  XLAT1: {at: [0, 1.8], label: "XLAT1"}
  PE1: {at: [2, 0.9], label: "PE1"}
  SRV: {at: [2, 2.7], kind: host, label: "SRV (RPKI cache)"}
  X1: {at: [5, 0], label: "X1 (AS 65010)"}
  X2: {at: [5, 1.8], label: "X2 (AS 65020)"}
  T: {at: [7.2, 0], kind: host, label: "server 203.0.113.129"}
links:
  - {a: CGN1, b: PE1, label: "iBGP"}
  - {a: XLAT1, b: PE1, label: "iBGP"}
  - {a: PE1, b: X1, label: "203.0.113.0/24"}
  - {a: PE1, b: X2, label: "203.0.113.128/25\n192.0.2.192/26\n192.0.2.0/24 and others"}
  - {a: X1, b: X2}
  - {a: PE1, b: SRV, label: "10.0.50.0/24"}
  - {a: X1, b: T}
frames:
  - {label: "AS 65000", nodes: [CGN1, XLAT1, PE1]}
:::

Announcing part of somebody else's block is called a BGP hijack, and nothing in BGP stops it. These are the lines of PE1's
table (excerpt).

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast
...
   Network            Next Hop            Metric LocPrf Weight Path
...
*  192.0.2.192/26     10.0.101.2                             0 65010 65020 i
*>                    10.0.102.2               0             0 65020 i
...
*> 203.0.113.0/24     10.0.101.2               0             0 65010 i
*                     10.0.102.2                             0 65020 65010 i
*  203.0.113.128/25   10.0.101.2                             0 65010 65020 i
*>                    10.0.102.2               0             0 65020 i
```

The address 203.0.113.129 is inside both 203.0.113.0/24 and 203.0.113.128/25. The longest match wins, so PE1 sends its packets
to X2 (10.0.102.2), which holds no such server: X2's own route for the /25 points to Null0. Five pings
from PE1 to 203.0.113.129 all fail, 0 percent (the output is in the [appendix](h8-m16-appendix.html)). Every router did what its
table said.

The damage does not stop at PE1. PE1 passes the /25 to its iBGP neighbors, and CGN1 installs it next to the /24.

```console
CGN1#show ip route 203.0.113.0
Routing entry for 203.0.113.0/24, 2 known subnets
  Variably subnetted with 2 masks
B        203.0.113.0/24 [200/0] via 10.255.0.1, 00:00:21
B        203.0.113.128/25 [200/0] via 10.255.0.1, 00:00:21
```

The same thing happens in IPv6: X1 announces 2001:db8:f00::/48, and X2 announces 2001:db8:f00:8000::/49, half of it
(section 3.4).

### 1.2 What came before: filters, one session at a time

- **Prefix filters on each session.** The operator lists, for each neighbor, the prefixes that the neighbor may announce.
  This works toward a customer with a few prefixes. For an upstream that carries the routes of everybody else, the list
  has no natural end.
- **Filters built from a registry.** Operators register in a routing registry (IRR) which AS announces which prefix, and a
  tool turns the entries into filters. The lists no longer have to be typed, but a filter is only as good as the entries,
  it has to be rebuilt when they change, and it still sits on each session of each router.

Both answer "may this neighbor send me this prefix?". Neither requires a statement signed by the holder of the prefix.

### 1.3 The answer: ask the holder

RPKI (Resource Public Key Infrastructure) turns the question around. The holder of an address block publishes a signed
statement that says which AS may originate it and how long a prefix may get. A router that has this data compares the
routes that it receives over eBGP with it.

- **The holder speaks, not the neighbor.** One statement covers the prefix on every session of every router.
- **The result is a label**: valid, invalid or not-found (section 2.2). The router's own configuration decides what to do
  with it (section 2.3).
- **Only the origin is checked.** The other ASes on the path are outside its scope. BGPsec is about those (section 4).

## 2. How it works

### 2.1 From the address holder to the router

The data starts at the holder of a block and ends in the router's table, in four steps.

:::topo
nodes:
  H: {at: [0, 0], kind: host, label: "address holder"}
  R: {at: [2.5, 0], label: "RPKI repositories"}
  V: {at: [5.2, 0], label: "validator"}
  C: {at: [5.2, 1.7], kind: host, label: "cache (SRV, StayRTR)"}
  PE: {at: [2.5, 1.7], label: "PE1"}
links:
  - {a: H, b: R, label: "ROA\n(signed)"}
  - {a: R, b: V, label: "certificates,\nROAs"}
  - {a: V, b: C, label: "VRPs"}
  - {a: C, b: PE, label: "RTR (TCP 8282)"}
frames:
  - {label: "on this board", nodes: [PE, C]}
:::

1. **ROA** (Route Origin Authorization). The holder signs an object with one origin AS, one or more prefixes, and optionally a
   maximum length for each. "AS 65010 may originate 203.0.113.0/24, no longer than /24" is a ROA.
2. **Repositories.** The ROAs, and the certificates that prove who holds which block, are published in RPKI repositories.
   The certificates form chains that end at trust anchors, such as the regional registries.
3. **Validator** (relying party software). It fetches all of this, starting from the trust anchors that its trust anchor
   locators (TALs) name, checks the signatures up each chain, and keeps only what verifies. What is left is a list of
   **VRPs** (Validated ROA Payload): a prefix, a maximum length and an origin AS. The certificates go no further than this.
4. **RTR** (RPKI-to-Router protocol). A cache hands the VRPs to routers over a TCP session. The router asks for the
   whole list (a Reset Query) or for the changes since a serial number (a Serial Query), and the cache may hint that something
   has changed (a Serial Notify). RFC 8210 allows plain TCP only when both are on the same trusted and controlled
   network, and it prefers TCP-AO.

On the board, steps 1 to 3 are not there. The cache on SRV is StayRTR. It reads its VRPs from a file and serves them
on TCP port 8282. The router cannot tell: RTR carries only the VRPs. The four are these.

| VRP prefix | Maximum length | Origin AS |
|---|---|---|
| 203.0.113.0/24 | 24 | 65010 |
| 192.0.2.0/24 | 25 | 65020 |
| 198.51.100.0/24 | 24 | 65000 |
| 2001:db8:f00::/48 | 48 | 65010 |

### 2.2 The three states

The router looks up every prefix that it receives over eBGP in the VRPs, with two tests.

- **Covered**: a VRP covers a route if the VRP's prefix is equal to it or shorter, and the bits that the VRP gives are the
  same.
- **Matched**: a VRP matches a route if it covers it, the route is not longer than the VRP's maximum length, and the origin
  AS of the route is the AS of the VRP. The origin AS is the last number of the AS path (the rightmost one).

Together they give the state of the route.

| State | Condition |
|---|---|
| not-found | no VRP covers the route |
| valid | at least one VRP matches it |
| invalid | at least one VRP covers it, and none matches |

Now the routes of the board, one at a time.

| Route (neighbor) | Origin AS | VRP that covers it | Length allowed? | AS the same? | State |
|---|---|---|---|---|---|
| 203.0.113.0/24 (X1) | 65010 | 203.0.113.0/24, max 24, AS 65010 | /24, yes | yes | valid |
| 203.0.113.0/24 (X2, path 65020 65010) | 65010 | the same | /24, yes | yes | valid |
| 203.0.113.128/25 (X2) | 65020 | 203.0.113.0/24, max 24, AS 65010 | /25, no | no | invalid |
| 192.0.2.0/24 (X2) | 65020 | 192.0.2.0/24, max 25, AS 65020 | /24, yes | yes | valid |
| 192.0.2.128/25 (X2) | 65020 | 192.0.2.0/24, max 25, AS 65020 | /25, yes | yes | valid |
| 192.0.2.192/26 (X2) | 65020 | 192.0.2.0/24, max 25, AS 65020 | /26, no | yes | invalid |
| 10.99.0.0/16 (X2) | 65020 | none | — | — | not-found |

- **203.0.113.128/25** is covered by X1's VRP, because the /25 is inside the /24, and it fails both halves of "matched":
  the length is over 24, and 65020 is not 65010. It is wrong twice; once would have been enough.
- **192.0.2.192/26** comes from the right AS and is still invalid. The maximum length of 25 is a statement too.
- **10.99.0.0/16** is covered by nobody. That is not an error: the holder has simply said nothing.
- **203.0.113.0/24 over X2** is valid although X2 stands in the path. The origin, 65010, is what is compared; the numbers in
  front of it are not looked at (section 4).

This is the table of PE1 when it computes the states and uses them (excerpt). The letter in the first column is the state.

```console
RP/0/RP0/CPU0:PE1#show bgp origin-as validity
...
Origin-AS validation codes: V valid, I invalid, N not-found, D disabled
    Network            Next Hop            Metric LocPrf Weight Path
N*  10.99.0.0/16       10.0.101.2                             0 65010 65020 i
N*>                    10.0.102.2               0             0 65020 i
V*  192.0.2.0/24       10.0.101.2                             0 65010 65020 i
V*>                    10.0.102.2               0             0 65020 i
V*  192.0.2.128/25     10.0.101.2                             0 65010 65020 i
V*>                    10.0.102.2               0             0 65020 i
I*  192.0.2.192/26     10.0.101.2                             0 65010 65020 i
I*                     10.0.102.2               0             0 65020 i
 *> 198.51.100.0/24    0.0.0.0                            32768 i
...
V*> 203.0.113.0/24     10.0.101.2               0             0 65010 i
V*                     10.0.102.2                             0 65020 65010 i
I*  203.0.113.128/25   10.0.101.2                             0 65010 65020 i
I*                     10.0.102.2               0             0 65020 i
```

Both paths of an invalid route are invalid, including the one that X1 passes on: the state depends on the prefix and
the origin, not on the neighbor. The aggregate that PE1 makes itself (198.51.100.0/24) carries no letter.

### 2.3 A state is a label until local policy uses it

RFC 6811 makes the order of things explicit. A BGP speaker must not exclude a route from its table or its selection as a side
effect of the state, unless it is configured to do so. Knowing and acting are separate, and IOS XR gives each step its own
line of configuration. This is what PE1 shows for 203.0.113.128/25 as the lines are added.

| Configured on PE1 | 203.0.113.128/25 in PE1's table | What carries 203.0.113.129 |
|---|---|---|
| the cache only (`rpki server`) | `Origin-AS validity: (disabled)`, best path X2 | the /25, to X2 |
| + `bgp origin-as validation enable` | `invalid`, best path still X2 | the /25, to X2 |
| + `bgp bestpath origin-as use validity` | `invalid`, `no best path` | 203.0.113.0/24, to X1 |
| + `bgp bestpath origin-as allow invalid` | `invalid`, best path X2 again (there is no valid path for the /25) | the /25, to X2 |

The second row is the one to remember. PE1 knows that the route is invalid, says so, and uses it.

The label can then be used in three places: in the selection of the best path (section 3.1), in a route policy that drops
routes as they arrive (section 3.2), and in iBGP, for routers that do not talk to a cache (section 3.3).

## 3. Configuring it in IOS XR and reading the output

### 3.1 The cache, the states and the best path

In IOS XR, the check has three parts, in two places. ① PE1 talks to the cache. ② PE1 compares the IPv4 routes
with the VRPs. ③ The best-path selection takes the states into account. The figure follows X2's route 203.0.113.128/25, and
then a packet to 203.0.113.129. The numbers in the figure are those in the notes of the configuration below. Rest the pointer on a
number (or tap it on a phone) to see that part of the configuration.

:::walk
legend: "Upper half: X2's route arrives, is compared with the VRPs and is left out of the selection. Lower half: a packet to 203.0.113.129. Blue numbers: the parts of the configuration."
rows:
  - {node: X2, say: ["~Announces 203.0.113.128/25, originated by AS 65020"]}
  - {wire: "[[203.0.113.128/25  path 65020]] _BGP UPDATE"}
  - panel: PE1
    sub: "IOS XRd"
    items:
      - ref: 1
        head: "**The VRPs** `rpki server 10.0.50.10`"
        say: ["Received from SRV over RTR and kept in PE1's own table"]
      - ref: 2
        head: "**The states** `bgp origin-as validation enable`"
        match:
          - ["203.0.113.0/24  max 24  AS 65010", false, "covers it; /25 > 24 and 65020 is not 65010"]
          - ["192.0.2.0/24  max 25  AS 65020", false, "does not cover it"]
          - ["198.51.100.0/24  max 24  AS 65000", false, "does not cover it"]
        then: ["→ covered, but no match: the state is **invalid**"]
      - ref: 3
        head: "**The selection** `bgp bestpath origin-as use validity`"
        match:
          - ["203.0.113.128/25  invalid  (both paths)", false, "not a candidate: no best path"]
          - ["203.0.113.0/24  valid  (from X1)", true, "a candidate, and the best path"]
        then: ["→ for 203.0.113.129 the longest match is now the /24"]
  - {wire: "[[IP → 203.0.113.129]] _toward X1"}
  - {node: X1, say: ["~Holds the server"]}
  - aside: "Without ③"
    say: ["~The state is computed and shown, but it is not used: the /25 is still the best path, and the packet goes to X2"]
  - aside: "Without ②"
    say: ["~The VRPs arrive, and every path shows `Origin-AS validity: (disabled)`: nothing changes"]
:::

:::config PE1 — the RPKI cache, the states of IPv4 routes, and the best path
router bgp 65000
 rpki server 10.0.50.10                      ## ① The cache. The routes themselves are not touched by this block
  transport tcp port 8282                    ## ① RTR over TCP, on the port where SRV listens
  refresh-time 30                            ## ① Ask the cache for changes every 30 seconds
 !
 address-family ipv4 unicast
  bgp origin-as validation enable            ## ② Compute a state for each IPv4 route. Off by default
  bgp bestpath origin-as use validity        ## ③ Leave invalid routes out of the best-path selection
 !
!
:::

Nothing is dropped on receipt. The invalid paths stay in the table, so you can see them.

**The cache.** `show bgp rpki server summary` gives the session, and the number of VRPs for IPv4 and IPv6.

```console
RP/0/RP0/CPU0:PE1#show bgp rpki server summary

Hostname/Address	Transport	State		Time		ROAs (IPv4/IPv6)
10.0.50.10		TCP:8282	ESTAB		00:00:23	3/1
```

`show bgp rpki server 10.0.50.10` adds the timers (excerpt).

```console
RP/0/RP0/CPU0:PE1#show bgp rpki server 10.0.50.10
...
  Connect state: ESTAB
...
  Protocol state: DATA_END
  Refresh  time: 30 seconds
  Response time: 30 seconds
  Purge time:     60 seconds
...
```

`Purge time` matters later. It is how long PE1 keeps the VRPs after the cache has gone (below).

**The VRPs.** `show bgp rpki table ipv4` lists them. The last column says where each one came from (section 3.4).

```console
RP/0/RP0/CPU0:PE1#show bgp rpki table ipv4

  Network                             Maxlen		Origin-AS	  Server
  192.0.2.0/24                         25		65020		  10.0.50.10
  198.51.100.0/24                      24		65000		  10.0.50.10
  203.0.113.0/24                       24		65010		  10.0.50.10

  Processed 3 RPKI entries
```

**The states.** `show bgp origin-as validity` is the BGP table with the letter in front (section 2.2). The plain `show bgp ipv4
unicast` has no such column: the state of a path is then found only in its detail, on the last line, `Origin-AS validity`. The
paths of a selected route show `best`; those of an invalid one, with ③ in place, show `no best path`.

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 203.0.113.128/25
...
Paths: (2 available, no best path)
  Not advertised to any peer
  Path #1: Received by speaker 0
  Not advertised to any peer
  65010 65020
    10.0.101.2 from 10.0.101.2 (10.255.1.1)
      Origin IGP, localpref 100, valid, external
      Received Path ID 0, Local Path ID 0, version 0
      Origin-AS validity: invalid
  Path #2: Received by speaker 0
  Not advertised to any peer
  65020
    10.0.102.2 from 10.0.102.2 (10.255.2.2)
      Origin IGP, metric 0, localpref 100, valid, external
      Received Path ID 0, Local Path ID 0, version 0
      Origin-AS validity: invalid
```

The word `valid` on the `Origin IGP` line is something else: it means that the path may be used, as in every BGP
display. The line that counts is `Origin-AS validity`. `Not advertised to any peer` follows from the same decision: a route
without a best path is announced to no one, so CGN1 and XLAT1 no longer hear the /25.

```console
RP/0/RP0/CPU0:PE1#show route ipv4 203.0.113.129

Routing entry for 203.0.113.0/24
  Known via "bgp 65000", distance 20, metric 0
  Tag 65010, type external
...
    10.0.101.2, from 10.0.101.2, BGP external
...
RP/0/RP0/CPU0:PE1#ping 203.0.113.129 count 3
...
!!!
Success rate is 100 percent (3/3), round-trip min/avg/max = 1/2/3 ms
```

**The order of the decision.** Does the state come before the length of the AS path, or after it? The test uses one prefix
with two paths: X1 prepends its AS three times, so the valid path of 203.0.113.0/24 is four AS numbers long, and X2
announces the same /24 itself, an invalid path of one.

| Configured on PE1 | Best path of 203.0.113.0/24 |
|---|---|
| validation only (the default selection) | the invalid path, one AS long |
| + `use validity` | the valid path, four long (the invalid one is not a candidate) |
| + `use validity` and `allow invalid` | the valid path, four long (both are candidates) |

The third row is the answer. Both paths are candidates there, and the valid one wins although it is longer, so the state is
decided before the length. The second row cannot show it: `use validity` alone leaves the invalid path out, and one
candidate needs no order. `allow invalid` lets an invalid path be selected again, as for the /25 in section 2.3, which has no
valid path. It takes effect only together with `use validity`.

**When the cache goes away.** The VRPs are a copy, and a copy ages. The cache on SRV was stopped while PE1 and an IOS XE router
(with its own RTR session and a refresh of 60 seconds, section 3.3) watched 192.0.2.192/26.

| Time after the cache stopped | IOS XR (PE1) | IOS XE |
|---|---|---|
| 5 s | session `NONE`; `invalid`, no best path | 3 VRPs; `invalid`, no best path |
| 40 s | the same | the same |
| 75 s | `not-found`, **best path** | the same |
| 110 s | the same | the same |
| 200 s | the same | 0 VRPs; `not-found`, **best path** |

The session drops at once, and the VRPs stay. On PE1, with a purge time of 60 seconds, the route is still invalid at 40
seconds and not-found at 75. With no VRP left to cover it, the route becomes not-found, and not-found routes are used.
203.0.113.128/25 is in the same position: nothing covers it any more. IOS XE kept the VRPs longer. In `show bgp rpki server
summary`, the State column reads `NONE` and the ROAs column `N/A`. The route itself looks like any other route without a
ROA.

| Command | What to look at |
|---|---|
| `show bgp rpki server summary` | `ESTAB`, the uptime, and the number of VRPs per address family |
| `show bgp rpki table ipv4` (or `ipv6`) | each VRP: prefix, maximum length, origin AS, where it came from |
| `show bgp origin-as validity` | the letter V, I or N in front of each IPv4 path, and `>` for the selected one |
| `show bgp ipv4 unicast <prefix>` | the `Origin-AS validity:` line of each path, and `no best path` |

:::drill xr-m16-1 xr-m16-2 xr-m16-3 xr-m16-4

### 3.2 Dropping on receipt

`use validity` leaves invalid routes in the table and out of the selection. A route policy can go further and throw them
away as they arrive, because the state is available as a condition. The policy belongs to one neighbor and one address family.

:::config PE1 — discard invalid routes from X2 when they arrive
route-policy X2-IN
  if validation-state is invalid then       ## The state that `bgp origin-as validation enable` gives to the route
    drop                                    ## Discard it: it does not enter the table
  endif
  pass                                      ## Everything else (valid and not-found) is accepted
end-policy
!
router bgp 65000
 neighbor 10.0.102.2                        ## X2 only
  address-family ipv4 unicast
   route-policy X2-IN in                    ## Instead of the policy that accepted everything
  !
 !
!
:::

Of the six routes that X2 sends, two are gone.

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast neighbors 10.0.102.2 routes
...
   Network            Next Hop            Metric LocPrf Weight Path
*> 10.99.0.0/16       10.0.102.2               0             0 65020 i
*> 192.0.2.0/24       10.0.102.2               0             0 65020 i
*> 192.0.2.128/25     10.0.102.2               0             0 65020 i
*  203.0.113.0/24     10.0.102.2                             0 65020 65010 i

Processed 4 prefixes, 4 paths
```

The /25 that X1 passes on is still there, and still invalid. The policy is on X2's session, so it has nothing to say about a path
that came in from X1.

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 203.0.113.128/25
...
Paths: (1 available, no best path)
...
  65010 65020
    10.0.101.2 from 10.0.101.2 (10.255.1.1)
      Origin IGP, localpref 100, valid, external
      Received Path ID 0, Local Path ID 0, version 0
      Origin-AS validity: invalid
```

Why drop on one session and only prefer on the others?

| | `use validity` (the best path) | `drop` in a route policy |
|---|---|---|
| Where it applies | every neighbor of the address family | the neighbors with the policy |
| The invalid path | stays in the table, not selected | is not in the table |
| What you can still see | the path and its state | the dropped path is not shown |
| Announced on | no (no best path) | no |

Dropping discards the evidence together with the route. `use validity` keeps the paths where you can look at them, and it is enough to
keep traffic off them. Neither one touches not-found: 10.99.0.0/16 is still accepted and selected, as it should be. The
absence of a statement is not a statement.

:::drill xr-m16-5

### 3.3 Carrying the result over iBGP

CGN1 and XLAT1 have no session with the cache. Once PE1 leaves the invalid routes out, they get no invalid routes, but they
cannot tell a valid route from one that was never checked. The state can travel with the routes: RFC 8097 defines an extended
community with the type 0x43, the subtype 0x00 and the state as its value (0 valid, 1 not-found, 2 invalid). It is for iBGP; a
router drops one that comes from an eBGP peer, by default.

The figure follows 192.0.2.0/24 from PE1 to CGN1.

:::walk
legend: "One valid route on its way to CGN1. Orange: the extended community that is added. Blue numbers: the parts of the configuration."
rows:
  - {node: X2, say: ["~Announces 192.0.2.0/24"]}
  - {wire: "[[192.0.2.0/24  path 65020]]"}
  - panel: PE1
    sub: "IOS XRd · has the VRPs"
    items:
      - say: ["~The state is valid (max 25, AS 65020)"]
      - ref: 1
        head: "**Attach the state** `bgp origin-as validation signal ibgp`"
        say: ["Here under `router bgp`; the address-family submode is documented too"]
  - {wire: "[[192.0.2.0/24]] [[!0x4300:0:0]] _valid. iBGP, toward 10.255.0.2"}
  - panel: CGN1
    sub: "IOS XE · no cache"
    items:
      - ref: 2
        head: "**Extended communities** `neighbor 10.255.0.1 send-community extended`"
        say: ["Configured first: ③ is refused without it"]
      - ref: 3
        head: "**Use the state** `neighbor 10.255.0.1 announce rpki state`"
        say: ["0x4300:0:0 → V, 0x4300:0:1 → N, in front of the route"]
  - aside: "Without ② and ③"
    say: ["~The community arrives and is listed, but the letter column stays empty"]
  - aside: "An invalid route"
    say: ["~PE1 does not announce it (no best path) → CGN1 has no line for it"]
:::

:::config PE1 — send the state in iBGP
router bgp 65000
 bgp origin-as validation signal ibgp        ## ① Attach the state to iBGP updates
!
:::

:::config CGN1 and XLAT1 — use the state that PE1 sends
router bgp 65000
 address-family ipv4
  neighbor 10.255.0.1 send-community extended   ## ② The state travels in an extended community
  neighbor 10.255.0.1 announce rpki state       ## ③ Use the state that this neighbor signals
 exit-address-family
!
:::

The order of ② and ③ counts. Without ②, IOS XE answers `announce rpki state` with
`% Configure send-community extended on the same neighbor or template first`.

Before ② and ③, CGN1 receives the community and shows it, but it does not use it: the column on the left is blank.

```console
CGN1#show ip bgp 192.0.2.0/24
...
    10.255.0.1 (metric 10) from 10.255.0.1 (10.255.0.1)
      Origin IGP, metric 0, localpref 100, valid, internal, best
      Extended Community: 0x4300:0:0
...
CGN1#show ip bgp
...
RPKI validation codes: V valid, I invalid, N Not found

     Network          Next Hop            Metric LocPrf Weight Path
 *>i  10.99.0.0/16     10.255.0.1               0    100      0 65020 i
 *>i  192.0.2.0        10.255.0.1               0    100      0 65020 i
...
```

After them, the same table has letters.

```console
CGN1#show ip bgp
...
     Network          Next Hop            Metric LocPrf Weight Path
N*>i  10.99.0.0/16     10.255.0.1               0    100      0 65020 i
V*>i  192.0.2.0        10.255.0.1               0    100      0 65020 i
V*>i  192.0.2.128/25   10.255.0.1               0    100      0 65020 i
V*>   198.51.100.0/28  0.0.0.0                  0         32768 i
N*>i  198.51.100.0     10.255.0.1                    100      0 i
V*>i  203.0.113.0      10.255.0.1               0    100      0 65010 i
CGN1#show ip bgp 192.0.2.0/24
...
      Origin IGP, metric 0, localpref 100, valid, internal, best
      Extended Community: 0x4300:0:0
      path 771058CA8D18 RPKI State valid
...
```

For a route with the community, the letter is what the sender said. Without one, CGN1 fills it in itself: `N` for a route from
iBGP (PE1's aggregate 198.51.100.0/24, which appears to come without the community) and `V` for its own 198.51.100.0/28. No
cache is configured on CGN1.

The same holds in the other direction. CGN1's own routes reach PE1 with the state 0, and PE1 shows it, marked as signalled.

```console
RP/0/RP0/CPU0:PE1#show bgp ipv4 unicast 198.51.100.0/28
...
      Origin IGP, metric 0, localpref 100, valid, internal, best, group-best
      Received Path ID 0, Local Path ID 1, version 87
      Extended community: VALIDITY:0 
      Origin-AS validity: valid (iBGP signalled)
```

PE1's own VRP for 198.51.100.0/24 has a maximum length of 24, so a /28 would not match it. Before ② and ③ on CGN1, PE1 had no
letter for this iBGP route at all. IOS XRd 26.1.1 did not compute a state for it, and shows the one that CGN1 sent. A signalled
state is taken as it stands.

**An IOS XE router with its own cache session** behaves differently. It validates as soon as the cache is configured, and by
default it does not select an invalid route.

:::config An IOS XE router — its own session with the cache (not part of the tasks)
router bgp 65010
 bgp rpki server tcp 10.0.50.10 port 8282 refresh 60     ## The cache. The states are computed at once
 bgp bestpath prefix-validate allow-invalid              ## Only if invalid routes should be selectable again
:::

```console
X1#show ip bgp 203.0.113.128/25
BGP routing table entry for 203.0.113.128/25, version 24
Paths: (1 available, no best path)
  Not advertised to any peer
  Refresh Epoch 1
  65020
    10.0.112.2 from 10.0.112.2 (10.255.2.2)
      Origin IGP, metric 0, localpref 100, valid, external
      path 727F2ECA2978 RPKI State invalid
...
```

With `allow-invalid`, the same route shows `I*>` in `show ip bgp`: it is invalid and selected.

:::drill xr-m16-6

### 3.4 IPv6 and the router's own authorizations

The check of section 3.1 is per address family. The cache is shared: one RTR session carries the IPv4 and IPv6 VRPs. The two
lines that act on them are not: each address family has its own.

:::config PE1 — the states of IPv6 routes, and the best path
router bgp 65000
 address-family ipv6 unicast
  bgp origin-as validation enable            ## Compute a state for each IPv6 route
  bgp bestpath origin-as use validity        ## Leave invalid IPv6 routes out of the selection
 !
!
:::

On this page, the state of an IPv6 route is read in its detail. `show bgp origin-as validity` lists IPv4, and it is refused with
`ipv6 unicast` after it. 2001:db8:f00:8000::/49 from X2 is covered by the VRP 2001:db8:f00::/48, whose maximum length is 48 and
whose AS is 65010, so it is invalid.

A router can also have authorizations of its own, without a cache. `rpki route` adds one by hand, with a maximum length and an
origin AS.

:::config PE1 — an authorization typed into the router
router bgp 65000
 rpki route 2001:db8:f00:8000::/49 max 49 origin 65020     ## A VRP of the router's own, next to those of the cache
!
:::

It counts like a VRP from the cache. In the excerpt, the cache's VRP is in the table and the two lines of the IPv6 address family
are in place, and the route of X2 is valid all the same: one authorization that matches is enough.

```console
RP/0/RP0/CPU0:PE1#show bgp rpki table ipv6

  Network                             Maxlen		Origin-AS	  Server
  2001:db8:f00::/48                    48		65010		  10.0.50.10
  2001:db8:f00:8000::/49               49		65020		  0.0.0.0

  Processed 2 RPKI entries
RP/0/RP0/CPU0:PE1#show bgp ipv6 unicast 2001:db8:f00:8000::/49
...
Paths: (1 available, best #1)
...
  65020
    2001:db8:102::2 from 2001:db8:102::2 (10.255.2.2)
      Origin IGP, metric 0, localpref 100, valid, external, best, group-best
      Received Path ID 0, Local Path ID 1, version 9
      Origin-AS validity: valid
```

The `Server` column tells the sources apart: an entry of the router itself has the server `0.0.0.0`. No entry of the cache can
overrule it. The table of PE1 is the sum of its sources, and one of them was a keyboard.

:::drill xr-m16-7 xr-m16-8

## 4. The rest of the path: BGPsec and ASPA

### 4.1 What origin validation does not check

Origin validation reads one number of the AS path. The path X2 shows for 203.0.113.0/24 is `65020 65010`, and the state of that
path is valid. Here X2 tells the truth: it passes X1's route on. A liar could write the same path. Any AS may announce
203.0.113.0/24 with an AS path that ends in 65010, and nothing in origin validation proves that AS 65010 handed the route
to it.

| The attack | Origin validation |
|---|---|
| announce the prefix from another AS (203.0.113.128/25 from 65020) | invalid: caught |
| announce a longer prefix than the maximum length | invalid: caught |
| announce the prefix with a forged path that ends in the right AS | valid: not caught |
| pass on a route that should not be passed on (a route leak) | not looked at |

### 4.2 BGPsec: every AS signs the next

BGPsec (RFC 8205) is an extension of BGP that covers the path itself. An update carries BGPsec_PATH in place of AS_PATH, and each
AS that passes the route on adds a signature. The signature covers what came before and also the AS that the update is sent to, the
target AS.

:::topo
nodes:
  X1: {at: [0, 0], label: "AS 65010 (origin)"}
  X2: {at: [3.6, 0], label: "AS 65020"}
  PE: {at: [7, 0], label: "AS 65000"}
links:
  - {a: X1, b: X2, label: "signature 1\nby 65010, for target 65020"}
  - {a: X2, b: PE, label: "signatures 1 and 2\n2 by 65020, for target 65000"}
:::

1. AS 65010 originates 203.0.113.0/24. It signs the prefix together with its own AS number and the target AS 65020.
2. AS 65020 decides to pass the route on. It adds its AS number and signs everything before it, with the target AS 65000.
3. A router of AS 65000 checks both signatures with the public keys of the two ASes. If a signature is missing, or does not match
   the AS numbers that it signs, the update is not valid.

A liar cannot copy the first signature into an update of its own: signature 1 says "for AS 65020", and only AS 65010 has the key. That
is the point of the target AS. A signature made for someone else is of no use to you.

| Piece | What it is |
|---|---|
| BGPsec_PATH | attribute 33, optional and non-transitive. A BGPsec update must not also carry AS_PATH |
| The key | ECDSA on curve P-256 with SHA-256 (RFC 8608). The private key signs, and stays in the AS |
| The certificate | an RPKI router certificate (RFC 8209) that ties the key to an AS number |
| How routers get public keys | Router Key PDUs in RTR version 1 (RFC 8210), from a cache, as the VRPs are |
| Capability | BGPsec is negotiated per direction and address family in the OPEN; the 4-byte AS capability is required |
| What it adds to a decision | a result, Valid or Not Valid, that local policy uses, as with the origin state |

The restrictions and costs follow from the signatures. An update carries one prefix. An update that would need an AS_SET (for an
aggregate) cannot carry BGPsec_PATH. The signature is made for one target AS, so each peer AS gets an update of its own, and the
receiver checks one signature per AS on the path. If an AS on the path does not speak BGPsec, the signatures end there,
and only the ASes before it still have the assurance. The guarantee itself is limited too: it says that the update really travelled
along the ASes listed, not that packets do, and a route that should not have been passed on is signed as readily as any
other.

Under `router bgp`, IOS XRd 26.1.1 and IOS XE 17.15 (IOL) refuse both `bgpsec` and `bgp bgpsec`.

```console
RP/0/RP0/CPU0:PE1(config-bgp)#bgpsec
                                 ^
% Invalid input detected at '^' marker.
RP/0/RP0/CPU0:PE1(config-bgp)#bgp bgpsec
                                   ^
% Invalid input detected at '^' marker.
X1(config-router)#bgpsec
                     ^
% Invalid input detected at '^' marker.

X1(config-router)#bgp bgpsec
                       ^
% Invalid input detected at '^' marker.
```

We found no description of BGPsec support in the Cisco documents we searched for the two systems. The blueprint lists BGPsec
under 1.5, which is about configuring and verifying control-plane security. Here there is nothing to type, so what is left is
to be able to explain it: what it signs, and what origin validation does not cover.

### 4.3 ASPA: another check, still being standardized

ASPA (Autonomous System Provider Authorization) is another signed object in RPKI. An AS lists the ASes that are its
providers, and a receiver can then recognize a path that cannot exist, such as one that goes down to a customer and back up. It is
not an RFC: it is being standardized in the IETF, as drafts. It does not replace the other checks; origin validation looks at the
origin AS, ASPA at the shape of the path, BGPsec at the signatures along it.

## 5. Pitfalls and a comparison

### 5.1 Pitfalls

- **A connected cache is not a check.** In IOS XR, `ESTAB` and 3 VRPs go together happily with `Origin-AS validity: (disabled)`
  on every path. The check has its own line per address family, and the best path has another.
- **The state is not in `show bgp ipv4 unicast`.** Use `show bgp origin-as validity`, or the last line of the path in
  `show bgp ipv4 unicast <prefix>`. A BGP table that looks normal can be full of invalid routes.
- **The maximum length applies to the holder too.** 192.0.2.192/26 comes from the right AS and is invalid, because the ROA says 25.
  An operator who splits a block has to change the ROA first. The other way round, a maximum length that is too generous
  authorizes announcements that nobody makes, so RFC 9319 advises against using it without need.
- **Not-found is not invalid.** A route that no VRP covers is used, and should be: where no ROA exists, there is nothing to
  compare. Dropping not-found drops 10.99.0.0/16, and everything else that nobody has signed for.
- **When the cache is gone, the protection is gone, after a while.** On PE1, with a purge time of 60 seconds, the route was still
  invalid at 40 seconds, and not-found and in use at 75. Watch the state of the RTR session.
- **A state that comes from iBGP is the sender's word.** PE1 (26.1.1) did not compute it again. And on IOS XE, `announce rpki state` needs
  `send-community extended` in place first; without the pair, the community is listed and not used.

### 5.2 IOS XR and IOS XE

| | IOS XR 26.1.1 | IOS XE 17.15 |
|---|---|---|
| The cache | `rpki server <address>`, with `transport tcp port <port>` | `bgp rpki server tcp <address> port <port> refresh <seconds>` |
| Validation starts | with `bgp origin-as validation enable` in each address family | with the cache |
| Invalid in the best path, by default | selected like any other; not with `bgp bestpath origin-as use validity` | not selected; selectable with `bgp bestpath prefix-validate allow-invalid` |
| The codes | `show bgp origin-as validity` (V, I, N); none in `show bgp` | the first column of `show ip bgp` (V, I, N); the column is there even when it is empty |
| The state of one path | `Origin-AS validity: invalid` | `RPKI State invalid` |
| Per neighbor | a route policy, `if validation-state is invalid then drop` | a route map, `match rpki` (documented; not used here) |
| To iBGP | `bgp origin-as validation signal ibgp` | `neighbor … send-community extended`, then `neighbor … announce rpki state` |
| When the cache is lost | purge time 60 s: invalid at 40 s, not-found at 75 s | refresh 60 s: VRPs still there at 110 s, gone at 200 s |

The default of IOS XR is the one that RFC 6811 asks for: a state alone excludes nothing. IOS XE excludes invalid routes
without being told. A network with both kinds of router has two opinions about the same route until somebody configures
them to agree.

Do Tasks M16-4, M16-5 and M16-6 in lab **XRT-19**. Tasks M16-4 and M16-5 start from a PE1 that has no origin validation for IPv4;
Task M16-6 is about IPv6.

<p class="tolab"><a href="/_learn?id=XRT-19">Open lab XRT-19 in the workspace</a> — <a href="h7-m16-practice-4.html">Tasks M16-4, M16-5, M16-6</a></p>

:::note
The output on this page was taken on IOS XRd 26.1.1 (PE1), Catalyst 8000V 17.15.1a (CGN1, XLAT1) and IOS XE 17.15, IOL (X1, X2), with
the RPKI cache StayRTR 0.6.4. Excerpts leave out lines and time stamps; the prompt and the command are joined on one line.
The following were taken on a second board, in which X2 also announced 203.0.113.0/24, one router did the work of CGN1 and
XLAT1, and the cache held the three IPv4 VRPs only (the IPv6 one was added for the block of section 3.4): the rows of the table in
section 2.3 for the cache only, for `validation enable` and for `allow invalid`; the `show bgp rpki server 10.0.50.10` output;
the prepending test; the loss of the cache (192.0.2.192/26); the IOS XE router with its own cache session; the console block of
section 3.4; and the refusals of `bgpsec`.
That the packets to 203.0.113.129 end at X2 follows from X2's configuration. That PE1's aggregate reaches CGN1 without the
extended community is inferred from its letter.
Sources: RFC 6480 (RPKI), RFC 6482 and RFC 9582 (ROA; the latter replaces the former), RFC 8630 (TAL), RFC 6811 (origin validation, the
three states, no exclusion unless configured), RFC 8481 (which routes are evaluated), RFC 8097 (the state in iBGP), RFC 8210 (RTR),
RFC 8205 (BGPsec), RFC 8608 (algorithms; it replaces RFC 8208), RFC 8209 (router certificates), RFC 9319 (maximum length). Cisco: Cisco 8000
BGP Configuration Guide, "BGP prefix origin validation mechanisms"; ASR 9000 Routing Configuration Guide 7.10.x, "Implementing BGP";
NCS 5500 BGP Command Reference; white paper "BGP RPKI with XR7 on Cisco 8000" (IOS XR 7.3.1); IOS XE "BGP—Origin AS Validation" (XE 16)
and BGP Command Reference (IOS XE). No IOS XR 26.1.1 guide for the topic was used. All read in November 2026.
Where documents and devices differ: on the default of IOS XE, the configuration guide and the command reference each contain both
statements (an invalid route is not selected by default; allowing invalid routes is the default behavior), and the device did not
select invalid routes. The ASR 9000 guide calls origin validation enabled by default in one place and disabled from 6.5.1 in another;
IOS XRd 26.1.1 was disabled. RFC 8481 says that a router must evaluate the routes of every source unless configured otherwise. The
white paper says that iBGP routes are not validated and become not-found without the extended community; PE1 showed no letter
for them. The white paper shows `signal ibgp` under the address family, and here it was entered under `router bgp`.
Not measured: the exact moment at which IOS XE forgets its VRPs (between 110 and 200 seconds), IOS XE `match rpki`, and the output of
`show bgp ipv6 unicast origin-as validity` with IPv6 routes in the table (the command is accepted). We found no description of BGPsec
support in the Cisco documents we searched for the two systems. On 30 November 2026, the IETF Datatracker listed the two ASPA drafts
(draft-ietf-sidrops-aspa-profile and draft-ietf-sidrops-aspa-verification) in IETF Last Call; they are not RFCs.
:::
